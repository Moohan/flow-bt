#!/usr/bin/env python3
"""Experiment A (LIVE): connect, static AUTH_KEY, subscribe to ALL notifiable +
indicatable characteristics, write ACTIVATE 0x02 every 5 s for 60 s.

Treat any 7-byte ``01 02 00 XX XX 00 00`` on ANY channel as a live reading.
If ACTIVATE produces >= 10 readings, save a fixture (tests/fixtures/, NO MAC)
with all captured notifications.

Research-only script (lives in research/, never in src/). Writes its run log
ONLY to research/captures/ (gitignored .log). Never records the device MAC or
AUTH_KEY in any committed file.

Run:  python research/live_experiment.py
"""
from __future__ import annotations

import asyncio
import logging
import struct
import time
from datetime import datetime, timezone
from pathlib import Path

from bleak import BleakScanner, BleakClient

from flow_bt.constants import (
    AUTH_KEY,
    CMD_ACTIVATE,
    UUID_AUTH,
    UUID_COMMAND,
    UUID_DATA,
    UUID_BATTERY,
)

LOG_DIR = Path("research/captures")
FIXTURE_DIR = Path("tests/fixtures")
LOG_DIR.mkdir(parents=True, exist_ok=True)

FLOW_SERVICE_BASE = "30390000-4E55-4C10-9DCE-B654F35FDF99"
LIVE_7BYTE_HEADER = bytes([0x01, 0x02, 0x00])
LIVE_7BYTE_FOOTER = bytes([0x00, 0x00])
ACTIVATE_PERIOD = 5.0
CAPTURE_SECONDS = 60.0
MIN_READINGS_FOR_FIXTURE = 10

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("live_experiment")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def is_live_reading(data: bytes) -> bool:
    """True for the 7-byte live pattern 01 02 00 XX XX 00 00 on any channel."""
    return (
        len(data) == 7
        and data[0:3] == LIVE_7BYTE_HEADER
        and data[5:7] == LIVE_7BYTE_FOOTER
    )


def decode_live_pm(data: bytes) -> float | None:
    if not is_live_reading(data):
        return None
    try:
        return struct.unpack("<H", data[3:5])[0] / 1000.0
    except struct.error:
        return None


async def find_flow_device() -> object | None:
    """Scan for the Flow 2 (advertises the custom service or a FLOW- name)."""
    print("Scanning 8 seconds for Flow 2 ...")
    pairs = await BleakScanner.discover(timeout=8.0, return_adv=True)
    for d, adv in pairs.values():
        uuids = adv.service_uuids or []
        name = d.name or ""
        if FLOW_SERVICE_BASE.lower() in [u.lower() for u in uuids] or "FLOW" in name.upper():
            return d
    for d, adv in pairs.values():
        if d.name and "FLOW" in d.name.upper():
            return d
    return None


class LiveCapture:
    """Collects notifications and detects live readings on any channel."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self.readings: list[float] = []
        self.command_writes: list[tuple[str, bytes]] = []

    def record_notification(self, handle: int, data: bytes) -> None:
        ts = now_iso()
        data_bytes = bytes(data)
        self.events.append({"ts": ts, "handle": handle, "size": len(data_bytes), "hex": data_bytes.hex(" ")})
        pm = decode_live_pm(data_bytes)
        if pm is not None:
            self.readings.append(pm)
            logger.info("LIVE READING handle=%d PM2.5=%.3f ug/m3  %s", handle, pm, data_bytes.hex(" "))

    def record_command_write(self, ts: str, data: bytes) -> None:
        self.command_writes.append((ts, bytes(data)))

    def fixture_text(self) -> str:
        lines: list[str] = []
        lines.append("# Flow 2 LIVE experiment fixture (Experiment A)")
        lines.append(f"# Session: {datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%SZ')}")
        lines.append(f"# Duration: {CAPTURE_SECONDS:.0f}s")
        lines.append(f"# Live readings captured: {len(self.readings)}")
        lines.append("# No device MAC address is recorded in this fixture.")
        for ts, data in self.command_writes:
            lines.append(f"# COMMAND WRITE: [{ts}] {data.hex(' ')}")
        lines.append("--- NOTIFICATIONS ---")
        for e in self.events:
            lines.append(f"[{e['ts']}] {e['size']} {e['hex']}")
        lines.append(f"# Total notifications captured: {len(self.events)}")
        return "\n".join(lines) + "\n"


async def main() -> None:
    device = await find_flow_device()
    if device is None:
        print("No Flow 2 device found in range.")
        return
    address = device.address
    print(f"Found Flow 2: {address}")
    capture = LiveCapture()
    run_log: list[str] = []

    def log(msg: str) -> None:
        run_log.append(f"[{now_iso()}] {msg}")
        logger.info(msg)

    log(f"Found Flow 2 device: {address}")
    async with BleakClient(address, timeout=20.0) as client:
        log("Connected.")
        # Auth with the static AUTH_KEY (Experiment A instruction).
        await client.write_gatt_char(UUID_AUTH, AUTH_KEY, response=True)
        log("Wrote static AUTH_KEY to AUTH (accepted).")
        # Subscribe to EVERY notifiable and indicatable characteristic.
        subscribed: list[int] = []
        for service in client.services:
            for ch in service.characteristics:
                props = set(ch.properties)
                if "notify" in props or "indicate" in props:
                    try:
                        await client.start_notify(
                            ch, lambda c, d, h=ch.handle: capture.record_notification(h, d)
                        )
                        subscribed.append(ch.handle)
                        log(f"Subscribed handle={ch.handle} uuid={ch.uuid} props={sorted(props)}")
                    except Exception as e:
                        log(f"Failed to subscribe handle={ch.handle}: {e}")
        log(f"Subscribed to {len(subscribed)} characteristic(s): {subscribed}")
        # Keep-alive + capture loop: ACTIVATE every 5 s for 60 s.
        log(f"Starting {CAPTURE_SECONDS:.0f}s capture, ACTIVATE every {ACTIVATE_PERIOD:.0f}s ...")
        deadline = time.monotonic() + CAPTURE_SECONDS
        next_activate = time.monotonic()
        while time.monotonic() < deadline:
            now = time.monotonic()
            if now >= next_activate:
                ts = now_iso()
                await client.write_gatt_char(UUID_COMMAND, CMD_ACTIVATE, response=True)
                capture.record_command_write(ts, CMD_ACTIVATE)
                log("COMMAND WRITE: ACTIVATE 02 (response=True)")
                next_activate += ACTIVATE_PERIOD
            await asyncio.sleep(0.25)
        log(f"Capture complete. Notifications={len(capture.events)} Live readings={len(capture.readings)}")
        for pm in capture.readings:
            log(f"LIVE READING PM2.5={pm:.3f} ug/m3")

    # Write run log ONLY to the gitignored captures dir.
    log_path = LOG_DIR / f"overnight_live_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%SZ')}.log"
    log_path.write_text("\n".join(run_log) + "\n", encoding="utf-8")
    print(f"Run log: {log_path}")

    # Save a fixture (NO MAC) only if the reading goal is met.
    if len(capture.readings) >= MIN_READINGS_FOR_FIXTURE:
        fixture_name = f"live_overnight_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%SZ')}.hex"
        fixture_path = FIXTURE_DIR / fixture_name
        fixture_path.write_text(capture.fixture_text(), encoding="utf-8")
        print(
            f"FIXTURE SAVED: {fixture_path} "
            f"({len(capture.readings)} readings, {len(capture.events)} notifications)"
        )
    else:
        print(
            f"GOAL NOT MET: {len(capture.readings)} live readings "
            f"(< {MIN_READINGS_FOR_FIXTURE}). No fixture saved."
        )


if __name__ == "__main__":
    asyncio.run(main())


