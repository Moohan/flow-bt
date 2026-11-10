#!/usr/bin/env python3
"""Experiment B + PAIRING (HISTORY): connect, pair/encrypt, write auth to AUTH,
subscribe to ALL notifiable + indicatable characteristics, send bare 0x06 to
COMMAND, capture 60 s.

This is history_experiment.py (Experiment B) with ONE addition: after connect
and before writing auth/commands, call ``await client.pair()`` so the WinRT
backend encrypts the link (bleak 3.0.2 on Windows). The phone app bonds with the
sensor; our earlier probes connected unencrypted. This tests whether encryption
is required for history to flow.

IMPORTANT AUTH NOTE: the per-session-1 AUTH value recovered from the btsnoop
capture via L2CAP fragment reassembly is ONLY 4/8 bytes
(`3f c2 f1 6a` + 4 missing bytes) — see research/captures/auth_reassembly.log.
The full 8-byte per-session value is NOT recoverable from that capture, and the
static AUTH_KEY from constants.py does NOT appear in the capture. Because a
complete 8-byte value is required, this experiment falls back to the static
AUTH_KEY (the complete value this device accepted for Experiment A live) and
records the outcome honestly. No MAC or AUTH value is written to any committed
file.

If history flows (any DATA notification after the 0x06 write), save a fixture
(tests/fixtures/, NO MAC).

Research-only script (research/, never in src/). Run log ONLY to
research/captures/ (gitignored .log).

Run:  python research/history_experiment_pairing.py
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path

from bleak import BleakScanner, BleakClient
from bleak.exc import BleakError

from flow_bt.constants import (
    AUTH_KEY,
    CMD_FETCH_HISTORY,
    UUID_AUTH,
    UUID_COMMAND,
    UUID_DATA,
    UUID_BATTERY,
)

LOG_DIR = Path("research/captures")
FIXTURE_DIR = Path("tests/fixtures")
LOG_DIR.mkdir(parents=True, exist_ok=True)

FLOW_SERVICE_BASE = "30390000-4E55-4C10-9DCE-B654F35FDF99"
CAPTURE_SECONDS = 60.0

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("history_experiment_pairing")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def find_flow_device() -> object | None:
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


class HistoryCapture:
    def __init__(self) -> None:
        self.events: list[dict] = []
        self.command_writes: list[tuple[str, bytes]] = []

    def record_notification(self, handle: int, data: bytes) -> None:
        data_bytes = bytes(data)
        self.events.append(
            {"ts": now_iso(), "handle": handle, "size": len(data_bytes), "hex": data_bytes.hex(" ")}
        )
        logger.info("NOTIFY handle=%d size=%d %s", handle, len(data_bytes), data_bytes.hex(" "))

    def record_command_write(self, ts: str, data: bytes) -> None:
        self.command_writes.append((ts, bytes(data)))

    def fixture_text(self) -> str:
        lines: list[str] = []
        lines.append("# Flow 2 HISTORY experiment fixture (Experiment B + PAIRING)")
        lines.append(f"# Session: {datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%SZ')}")
        lines.append(f"# Duration: {CAPTURE_SECONDS:.0f}s")
        lines.append(f"# Notifications captured: {len(self.events)}")
        lines.append(
            "# Auth used: static AUTH_KEY + pairing/encryption (full per-session-1 "
            "value unrecoverable from capture)"
        )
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
    capture = HistoryCapture()
    run_log: list[str] = []

    def log(msg: str) -> None:
        run_log.append(f"[{now_iso()}] {msg}")
        logger.info(msg)

    log(f"Found Flow 2 device: {address}")
    async with BleakClient(address, timeout=20.0) as client:
        log("Connected.")
        # --- Path 1: pair before auth/commands so the link is encrypted ---
        try:
            log("Calling client.pair() (WinRT bonding/encryption) ...")
            await client.pair()
            log("client.pair() returned (link paired/encrypted).")
        except BleakError as e:
            log(f"client.pair() FAILED: {e}")
        except Exception as e:  # noqa: BLE001 - report any pairing surprise
            log(f"client.pair() raised {type(e).__name__}: {e}")
        # AUTH: static AUTH_KEY (fallback; per-session-1 value unrecoverable).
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
        # Send bare 0x06 FETCH_HISTORY to COMMAND once.
        ts = now_iso()
        await client.write_gatt_char(UUID_COMMAND, CMD_FETCH_HISTORY, response=True)
        capture.record_command_write(ts, CMD_FETCH_HISTORY)
        log("COMMAND WRITE: 06 FETCH_HISTORY (response=True)")
        # Capture for 60 s.
        log(f"Capturing for {CAPTURE_SECONDS:.0f}s ...")
        await asyncio.sleep(CAPTURE_SECONDS)
        log(f"Capture complete. Notifications={len(capture.events)}")

    log_path = LOG_DIR / f"overnight_history_pairing_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%SZ')}.log"
    log_path.write_text("\n".join(run_log) + "\n", encoding="utf-8")
    print(f"Run log: {log_path}")

    if capture.events:
        fixture_name = f"history_overnight_pairing_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%SZ')}.hex"
        fixture_path = FIXTURE_DIR / fixture_name
        fixture_path.write_text(capture.fixture_text(), encoding="utf-8")
        print(f"FIXTURE SAVED: {fixture_path} ({len(capture.events)} notifications)")
        print("HISTORY FLOWS: YES")
    else:
        print("HISTORY FLOWS: NO (zero notifications). No fixture saved.")


if __name__ == "__main__":
    asyncio.run(main())

