#!/usr/bin/env python3
"""
Research script: R2 live-stream polish against a real Flow 2 sensor.

Full app cycle: connect, static AUTH_KEY, subscribe DATA notifications,
read battery, activate live streaming (ACTIVATE 0x02 to COMMAND), capture
for 30 s, count live (20-byte) DATA notifications and decode PM2.5.
Goal: 10 or more live notifications.

If ACTIVATE yields nothing, falls back to polling 01 05 00 (the legacy
trigger documented in the R2 overnight resolution).

Run log is saved to research/captures/*.log (gitignored). The device
address is a required CLI argument and is never written to any file.
"""
from __future__ import annotations

import argparse
import asyncio
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bleak import BleakClient

from flow_bt.constants import (  # noqa: E402
    AUTH_KEY,
    CMD_ACTIVATE,
    UUID_AUTH,
    UUID_BATTERY,
    UUID_COMMAND,
    UUID_DATA,
)
from flow_bt.protocol import decode_live_pm_value  # noqa: E402

CAPTURE_DIR = Path(__file__).resolve().parent.parent / "research" / "captures"
CAPTURE_SECONDS = 30.0
GOAL_LIVE_NOTIFICATIONS = 10
CONNECT_TIMEOUT = 20.0


def session_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hex_bytes(data: bytes) -> str:
    return data.hex(" ")


class LiveRecorder:
    def __init__(self, address: str, logfile: Path) -> None:
        self.address = address
        self.logfile = logfile
        self.live_notifications: list[tuple[str, int, bytes, Optional[float]]] = []
        self.command_indications: list[tuple[str, bytes]] = []
        self.battery_level: Optional[int] = None

    def log(self, kind: str, detail: str) -> None:
        ts = iso_now()
        line = f"[{ts}] {kind}: {detail}"
        print(line)
        with open(self.logfile, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def on_data(self, sender: int, data: bytearray) -> None:
        payload = bytes(data)
        pm = decode_live_pm_value(payload) if len(payload) == 20 else None
        self.live_notifications.append((iso_now(), len(payload), payload, pm))
        self.log(
            "DATA NOTIFY",
            f"size={len(payload)} hex={hex_bytes(payload)}"
            + (f" pm25={pm:.2f} ug/m3" if pm is not None else ""),
        )

    def on_command(self, sender: int, data: bytearray) -> None:
        payload = bytes(data)
        self.command_indications.append((iso_now(), payload))
        self.log("COMMAND INDICATE", f"size={len(payload)} hex={hex_bytes(payload)}")


async def find_characteristic(client: BleakClient, uuid: str):
    target = uuid.lower()
    for service in client.services:
        for char in service.characteristics:
            if char.uuid.lower() == target:
                return char
    return None


async def run_polish(address: str) -> int:
    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    logfile = CAPTURE_DIR / f"live-polish-{session_id()}.log"

    recorder = LiveRecorder(address, logfile)
    recorder.log("RUN", f"live polish session={session_id()}")
    recorder.log("ADDR", f"device={address}")
    recorder.log("START", iso_now())

    client = BleakClient(address, timeout=CONNECT_TIMEOUT)
    try:
        recorder.log("CONNECT", f"connecting to {address}")
        await client.connect()
        recorder.log("CONNECT", "connected")

        auth_char = await find_characteristic(client, UUID_AUTH)
        command_char = await find_characteristic(client, UUID_COMMAND)
        data_char = await find_characteristic(client, UUID_DATA)
        battery_char = await find_characteristic(client, UUID_BATTERY)
        for name, char in (("AUTH", auth_char), ("COMMAND", command_char),
                           ("DATA", data_char), ("BATTERY", battery_char)):
            if char is None:
                recorder.log("ERROR", f"{name} characteristic not found")
                return 1
            recorder.log("DISCOVER", f"{name} handle={char.handle} properties={char.properties}")

        recorder.log("AUTH", f"writing AUTH_KEY ({len(AUTH_KEY)} bytes) to AUTH (response=True)")
        await client.write_gatt_char(auth_char, AUTH_KEY, response=True)
        recorder.log("AUTH", "AUTH_KEY write accepted")

        if battery_char:
            try:
                batt = await client.read_gatt_char(battery_char)
                recorder.battery_level = int(batt[0]) if batt else None
                recorder.log("BATTERY", f"read battery: {recorder.battery_level}% raw={batt.hex(' ')}")
            except Exception as exc:  # noqa: BLE001
                recorder.log("BATTERY", f"read failed: {exc}")

        await client.start_notify(data_char, recorder.on_data)
        recorder.log("SUBSCRIBE", "DATA notifications subscribed")
        await client.start_notify(command_char, recorder.on_command)
        recorder.log("SUBSCRIBE", "COMMAND indications subscribed")

        # Activate live stream (ACTIVATE 0x02 = keep-alive / live trigger)
        recorder.log("COMMAND WRITE", f"ACTIVATE {CMD_ACTIVATE.hex()} (response=True)")
        await client.write_gatt_char(command_char, CMD_ACTIVATE, response=True)
        recorder.log("CAPTURE", f"capturing live stream for {CAPTURE_SECONDS:.0f} seconds")
        await asyncio.sleep(CAPTURE_SECONDS)

        live_count = len(recorder.live_notifications)
        recorder.log("RESULT-ACTIVATE", f"{live_count} live notifications")

        # Fallback: legacy poll trigger if ACTIVATE produced nothing
        if live_count == 0:
            recorder.log("COMMAND WRITE", "legacy poll 01 05 00 (response=True)")
            await client.write_gatt_char(command_char, bytes.fromhex("010500"), response=True)
            recorder.log("CAPTURE", f"capturing live stream for {CAPTURE_SECONDS:.0f} seconds (poll)")
            await asyncio.sleep(CAPTURE_SECONDS)
            live_count = len(recorder.live_notifications)
            recorder.log("RESULT-POLL", f"{live_count} live notifications")

    finally:
        if client.is_connected:
            try:
                await client.disconnect()
                recorder.log("DISCONNECT", "disconnected cleanly")
            except Exception as exc:  # noqa: BLE001
                recorder.log("DISCONNECT", f"disconnect error: {exc}")

    # --- summary ---
    pm_values = [pm for _, _, _, pm in recorder.live_notifications if pm is not None]
    recorder.log("SUMMARY", f"battery={recorder.battery_level}%")
    recorder.log("SUMMARY", f"live notifications total={live_count}")
    if pm_values:
        recorder.log("SUMMARY",
                     f"pm25 min={min(pm_values):.2f} max={max(pm_values):.2f} "
                     f"avg={sum(pm_values) / len(pm_values):.2f} ug/m3")
    sizes = [s for _, s, _, _ in recorder.live_notifications]
    if sizes:
        recorder.log("SUMMARY", f"live sizes: min={min(sizes)} max={max(sizes)}")
    recorder.log("SUMMARY", f"command indications={len(recorder.command_indications)}")
    recorder.log("GOAL", f">={GOAL_LIVE_NOTIFICATIONS} live notifications: "
             f"{'MET' if live_count >= GOAL_LIVE_NOTIFICATIONS else 'NOT MET'}")
    recorder.log("FINISH", iso_now())

    print(f"\nRun log written to {logfile}")
    return 0


async def main(address: str) -> int:
    return await run_polish(address)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="R2 live-stream polish against a real Flow 2 sensor"
    )
    parser.add_argument("address", help="Flow 2 BLE device address (not hardcoded anywhere)")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.address)))