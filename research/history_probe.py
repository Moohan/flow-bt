#!/usr/bin/env python3
"""
Research script: probe the Flow 2 history trigger on real hardware.

Implements part 2(a)-(d) of the history validation:

  (a) connect, write static AUTH_KEY to AUTH, subscribe to DATA notifications
      and COMMAND indications, read battery, send bare 0x06 to COMMAND,
      capture everything for 30 s.
  (b) if no history-sized (>20 byte) DATA notifications arrive: retry with the
      captured multi-byte app writes 06 42 89 62 bf, then 06 46 cf.
  (c) if still nothing: replay the session-1 opening sequence from
      docs/research/capture-analysis-2 with the per-session auth bytes -- NOT
      possible here: the btsnoop capture truncated those bytes and they are
      referenced symbolically only, so this step is recorded as an open gap
      rather than fabricated.
  (d) save a fixture of raw history notifications (no MAC inside) under
      tests/fixtures/ and report packet counts, sizes, timing.

Run logs are saved to research/captures/*.log (gitignored via *.log). The
device address is a required CLI argument and is never recorded in the fixture.

Usage (real hardware required):
    python research/history_probe.py <device_address>
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bleak import BleakClient

from flow_bt.constants import (  # noqa: E402  (import after path insert)
    AUTH_KEY,
    CMD_FETCH_HISTORY,
    UUID_AUTH,
    UUID_BATTERY,
    UUID_COMMAND,
    UUID_DATA,
)

CAPTURE_DIR = Path(__file__).resolve().parent.parent / "research" / "captures"
FIXTURE_DIR = Path(__file__).resolve().parent.parent / "tests" / "fixtures"

PHASE1_SECONDS = 30.0
PHASE_RETRY_SECONDS = 15.0

# Captured app writes to COMMAND that begin with the 0x06 trigger.  Trailing
# bytes are unproven as arguments (capture-analysis-2 shows bare 0x06 triggered
# history 16x); retried in part 2(b) only if bare 0x06 yields nothing.
RETRY_WRITES = [bytes([0x06, 0x42, 0x89, 0x62, 0xBF]), bytes([0x06, 0x46, 0xCF])]

CONNECT_TIMEOUT = 20.0


def session_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hex_bytes(data: bytes) -> str:
    return data.hex(" ")


class Event:
    """One timestamped observation from the probe session."""

    def __init__(self, kind: str, detail: str) -> None:
        self.ts = iso_now()
        self.kind = kind
        self.detail = detail

    def line(self) -> str:
        return f"[{self.ts}] {self.kind}: {self.detail}"


class ProbeRecorder:
    """Capture every notification/indication during a history probe."""

    def __init__(self, address: str) -> None:
        self.address = address
        self.logfile: Optional[Path] = None
        self.events: list[Event] = []
        self.data_notifications: list[tuple[str, int, bytes]] = []  # ts, size, data
        self.command_indications: list[tuple[str, bytes]] = []
        self.battery_level: Optional[int] = None

    def log(self, kind: str, detail: str) -> None:
        ev = Event(kind, detail)
        self.events.append(ev)
        print(ev.line())
        if self.logfile is not None:
            with open(self.logfile, "a", encoding="utf-8") as fh:
                fh.write(ev.line() + "\n")

    def on_data(self, sender: int, data: bytearray) -> None:
        payload = bytes(data)
        self.data_notifications.append((iso_now(), len(payload), payload))
        self.log(
            "DATA NOTIFY",
            f"size={len(payload)} hex={hex_bytes(payload)}",
        )

    def on_command(self, sender: int, data: bytearray) -> None:
        payload = bytes(data)
        self.command_indications.append((iso_now(), payload))
        self.log("COMMAND INDICATE", f"size={len(payload)} hex={hex_bytes(payload)}")


async def find_characteristic(client: BleakClient, uuid: str):
    """Return the first characteristic matching *uuid* (case-insensitive)."""
    target = uuid.lower()
    for service in client.services:
        for char in service.characteristics:
            if char.uuid.lower() == target:
                return char
    return None


async def run_probe(address: str) -> int:
    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)

    recorder = ProbeRecorder(address)
    run_log = CAPTURE_DIR / f"history-probe-{session_id()}.log"
    recorder.logfile = run_log

    def writelog(text: str) -> None:
        with open(run_log, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")

    recorder.log("RUN", f"history probe session={session_id()}")
    recorder.log("ADDR", f"device={address}")
    recorder.log("START", iso_now())

    client = BleakClient(address, timeout=CONNECT_TIMEOUT)
    try:
        recorder.log("CONNECT", f"connecting to {address} (timeout={CONNECT_TIMEOUT}s)")
        await client.connect()
        recorder.log("CONNECT", "connected")

        # --- discover characteristics by UUID ---
        auth_char = await find_characteristic(client, UUID_AUTH)
        command_char = await find_characteristic(client, UUID_COMMAND)
        data_char = await find_characteristic(client, UUID_DATA)
        battery_char = await find_characteristic(client, UUID_BATTERY)
        for name, char in (
            ("AUTH", auth_char),
            ("COMMAND", command_char),
            ("DATA", data_char),
            ("BATTERY", battery_char),
        ):
            if char is None:
                recorder.log("ERROR", f"{name} characteristic not found")
                return 1
            recorder.log(
                "DISCOVER",
                f"{name} handle={char.handle} properties={char.properties}",
            )

        # --- (a) authenticate with static AUTH_KEY ---
        recorder.log(
            "AUTH",
            f"writing AUTH_KEY ({len(AUTH_KEY)} bytes) to AUTH (response=True)",
        )
        await client.write_gatt_char(auth_char, AUTH_KEY, response=True)
        recorder.log("AUTH", "AUTH_KEY write accepted")

        # --- battery read ---
        if battery_char:
            try:
                batt = await client.read_gatt_char(battery_char)
                recorder.battery_level = int(batt[0]) if batt else None
                recorder.log(
                    "BATTERY",
                    f"read battery: {recorder.battery_level}% raw={batt.hex(' ')}",
                )
            except Exception as exc:  # noqa: BLE001  (log and continue)
                recorder.log("BATTERY", f"read failed: {exc}")

        # --- subscribe to DATA notifications + COMMAND indications ---
        await client.start_notify(data_char, recorder.on_data)
        recorder.log("SUBSCRIBE", "DATA notifications subscribed")
        await client.start_notify(command_char, recorder.on_command)
        recorder.log("SUBSCRIBE", "COMMAND indications subscribed")

        async def capture_window(seconds: float) -> None:
            recorder.log("CAPTURE", f"capturing for {seconds:.0f} seconds")
            await asyncio.sleep(seconds)

        def history_sized_count() -> int:
            return sum(1 for _, size, _ in recorder.data_notifications if size > 20)

        # --- (a) phase 1: bare 0x06 trigger ---
        recorder.log("COMMAND WRITE", f"bare {CMD_FETCH_HISTORY.hex()} (response=True)")
        await client.write_gatt_char(command_char, CMD_FETCH_HISTORY, response=True)
        await capture_window(PHASE1_SECONDS)
        n1 = history_sized_count()
        recorder.log(
            "PHASE1",
            f"bare 0x06: {len(recorder.data_notifications)} DATA notifications, "
            f"{n1} history-sized (>20 B), "
            f"{len(recorder.command_indications)} COMMAND indications",
        )

        # --- (b) phase 2: captured multi-byte forms if nothing arrived ---
        phase = 2
        for write_bytes in RETRY_WRITES:
            if n1 > 0:
                break
            recorder.log("COMMAND WRITE", f"retry {hex_bytes(write_bytes)} (response=True)")
            await client.write_gatt_char(command_char, write_bytes, response=True)
            await capture_window(PHASE_RETRY_SECONDS)
            n1 = history_sized_count()
            recorder.log(
                f"PHASE{phase}",
                f"{write_bytes.hex()}: "
                f"{len(recorder.data_notifications)} DATA notifications, "
                f"{n1} history-sized, "
                f"{len(recorder.command_indications)} COMMAND indications",
            )
            phase += 1

    finally:
        if client.is_connected:
            try:
                await client.disconnect()
                recorder.log("DISCONNECT", "disconnected cleanly")
            except Exception as exc:  # noqa: BLE001  (log and continue)
                recorder.log("DISCONNECT", f"disconnect error: {exc}")

    # --- (d) summary + fixture ---
    history_notifications = [
        (t, s, d) for t, s, d in recorder.data_notifications if s > 20
    ]
    sizes = [s for _, s, d in history_notifications]
    total_bytes = sum(sizes)
    first_ts = history_notifications[0][0] if history_notifications else None
    last_ts = history_notifications[-1][0] if history_notifications else None

    writelog("")
    writelog("# SUMMARY")
    writelog(f"# DATA notifications total: {len(recorder.data_notifications)}")
    writelog(f"# History-sized (>20 B) notifications: {len(history_notifications)}")
    writelog(f"# COMMAND indications: {len(recorder.command_indications)}")
    writelog(f"# Battery: {recorder.battery_level}")
    if sizes:
        writelog(
            f"# History sizes: min={min(sizes)} max={max(sizes)} "
            f"avg={total_bytes / len(sizes):.0f} total_bytes={total_bytes}"
        )
        writelog(f"# First history notification: {first_ts}")
        writelog(f"# Last history notification:  {last_ts}")
    else:
        writelog("# No history-sized notifications received in any phase")
    writelog("# End reason: capture window exhausted")
    writelog(f"# Finished: {iso_now()}")

    print(f"\nRun log written to {run_log}")

    if history_notifications:
        fixture_path = FIXTURE_DIR / f"history_hw_{session_id()}.hex"
        with open(fixture_path, "w", encoding="utf-8") as fh:
            fh.write("# HISTORY PROBE FIXTURE (raw hardware capture)\n")
            fh.write(f"# Session: {session_id()}\n")
            fh.write("# Device address: passed via CLI (not recorded in fixture)\n")
            fh.write("# Command: FETCH_HISTORY 06 written to COMMAND …0101 (response=True)\n")
            fh.write(
                "# Retries: 06 42 89 62 bf, then 06 46 cf (only if bare 0x06 silent)\n"
            )
            fh.write("\n")
            fh.write(f"# CHAR {UUID_COMMAND} handle=... properties=indicate,write\n")
            fh.write(f"# CHAR {UUID_DATA} handle=... properties=notify\n")
            fh.write(f"# CHAR {UUID_BATTERY} handle=... properties=notify,read\n")
            fh.write(f"# COMMAND WRITE: [{iso_now()}] {CMD_FETCH_HISTORY.hex(' ')}\n")
            fh.write("\n")
            fh.write("--- NOTIFICATIONS ---\n")
            fh.write("\n")
            for ts, size, data in history_notifications:
                fh.write(f"[{ts}] {size:02d} {hex_bytes(data)}\n")
            fh.write("\n")
            fh.write(f"# Total notifications captured: {len(history_notifications)}\n")
            fh.write(f"# Max notification size observed: {max(sizes)}\n")
            fh.write(f"# Total history bytes: {total_bytes}\n")
            fh.write(f"# Command write at: {iso_now()}\n")
            fh.write("# Download ended by: capture window exhausted\n")
        print(
            f"Fixture written to {fixture_path} "
            f"({len(history_notifications)} notifications, {total_bytes} bytes)"
        )
    else:
        print("No history notifications captured; no fixture written.")

    return 0


async def main(address: str) -> int:
    return await run_probe(address)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Probe the Flow 2 history trigger on real hardware"
    )
    parser.add_argument(
        "address",
        help="Flow 2 BLE device address (not hardcoded anywhere)",
    )
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.address)))