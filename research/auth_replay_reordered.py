#!/usr/bin/env python3
"""
Research script: reordered connect cycle matching the Plume app's subscription
order EXACTLY, then writing the current AUTH mailbox value and FETCH_HISTORY.

Sequence (per the user's Task 3 hardware instruction, reordered to match the app):
  1. connect to the Flow 2
  2. subscribe to DATA notifications (CCCD) and COMMAND indications (CCCD) FIRST
  3. read the current AUTH mailbox value (8 bytes last written by the app)
  4. write that exact value back to AUTH (WRITE_REQ, response=True)
  5. write bare 0x06 to COMMAND (WRITE_REQ, response=True) — FETCH_HISTORY
  6. capture 60 seconds of notifications, logging EVERY one (timestamp, size, hex)
  7. clean disconnect

This is research-only (lives in research/, never in src/). Run logs go ONLY to
research/captures/ (gitignored). No MAC address or secret value is written to a
committed file; runtime console output may include the mailbox value.

Usage:
    python research/auth_replay_reordered.py [--address <addr>]

The sensor should be connectable (not bonded to the phone at the moment). The
script reads the mailbox value fresh from the device, so no prior app sync is
needed in this script itself.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bleak import BleakScanner, BleakClient

from flow_bt.constants import (  # noqa: E402  (import after path insert)
    CMD_FETCH_HISTORY,
    UUID_AUTH,
    UUID_COMMAND,
    UUID_DATA,
)

CAPTURE_SECONDS = 60.0
CONNECT_TIMEOUT = 20.0
LOG_DIR = Path("research/captures")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def session_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")


def hex_bytes(data: bytes) -> str:
    return data.hex(" ")


def characteristic_by_uuid(client: BleakClient, uuid: str):
    """Return the characteristic matching uuid, searching every service."""
    for service in client.services:
        for ch in service.characteristics:
            if str(ch.uuid).lower() == uuid.lower():
                return ch
    return None


class Capture:
    """Collects timestamped notifications/indications during one run."""

    def __init__(self) -> None:
        self.events: list[tuple[str, int, bytes]] = []
        self.data_notifications: list[tuple[str, int, bytes]] = []
        self.command_indications: list[tuple[str, bytes]] = []
        self.command_handle: int | None = None
        self.data_handle: int | None = None


async def scan_for_flow() -> object | None:
    """Scan 8 s for the Flow 2 (advertises the custom service or a FLOW- name)."""
    from flow_bt.constants import FLOW_SERVICE_BASE  # noqa: E402

    print("Scanning 8 seconds for Flow 2 ...")
    pairs = await BleakScanner.discover(timeout=8.0, return_adv=True)
    for d, adv in pairs.values():
        uuids = [str(u).lower() for u in (adv.service_uuids or [])]
        name = d.name or ""
        if FLOW_SERVICE_BASE.lower() in uuids or "FLOW" in name.upper():
            return d
    for d, adv in pairs.values():
        if d.name and "FLOW" in d.name.upper():
            return d
    return None


async def main() -> int:
    parser = argparse.ArgumentParser(
        description="Reordered connect cycle (subscribe first, then auth, then 06) on real hardware.",
    )
    parser.add_argument("--address", help="Flow 2 BLE device address (scanned if omitted)")
    args = parser.parse_args()

    run_log: list[str] = []

    def log(msg: str) -> None:
        line = f"[{now_iso()}] {msg}"
        print(line)
        run_log.append(line)

    address = args.address
    if address is None:
        device = await scan_for_flow()
        if device is None:
            log("ERROR: Flow 2 not found by scanning; pass --address explicitly.")
            return 1
        address = device.address
        log(f"Discovered Flow 2 at {address}")
    else:
        log(f"Using supplied address {address}")

    capture = Capture()

    async with BleakClient(address, timeout=CONNECT_TIMEOUT) as client:
        log(f"Connected: {client.is_connected}")
        services_resolved = False
        for _ in range(20):
            if client.services:
                services_resolved = True
                break
            await asyncio.sleep(0.25)
        if not services_resolved:
            log("ERROR: services did not resolve.")
            return 1

        command_ch = characteristic_by_uuid(client, UUID_COMMAND)
        data_ch = characteristic_by_uuid(client, UUID_DATA)
        auth_ch = characteristic_by_uuid(client, UUID_AUTH)
        if command_ch is None or data_ch is None or auth_ch is None:
            log(
                "ERROR: characteristics not found "
                f"(COMMAND={command_ch is not None} DATA={data_ch is not None} "
                f"AUTH={auth_ch is not None})."
            )
            return 1
        log(
            f"Resolved: COMMAND handle={command_ch.handle} DATA handle={data_ch.handle} "
            f"AUTH handle={auth_ch.handle}"
        )

        # Subscribe to DATA notify + COMMAND indicate CCCDs FIRST (before auth write).
        capture.command_handle = command_ch.handle
        capture.data_handle = data_ch.handle

        def make_handler(cap: Capture):
            def handler(sender: int, data: bytearray) -> None:
                ts = now_iso()
                data = bytes(data)
                cap.events.append((ts, len(data), data))
                if sender == cap.command_handle:
                    cap.command_indications.append((ts, data))
                elif sender == cap.data_handle:
                    cap.data_notifications.append((ts, len(data), data))
            return handler

        subscribed: list[int] = []
        for ch, desc in ((data_ch, "DATA notify"), (command_ch, "COMMAND indicate")):
            try:
                await client.start_notify(ch, make_handler(capture))
                subscribed.append(ch.handle)
                log(f"Subscribed {desc} handle={ch.handle} uuid={str(ch.uuid)}")
            except Exception as e:  # noqa: BLE001 (research script; log and continue)
                log(f"Failed to subscribe {desc} handle={ch.handle}: {e}")
        log(f"Subscribed to {len(subscribed)} characteristic(s): {subscribed}")
        # Read the current AUTH mailbox value.
        try:
            auth_value = await client.read_gatt_char(auth_ch)
            auth_value = bytes(auth_value)
            log(f"AUTH mailbox read: {hex_bytes(auth_value)} (len={len(auth_value)})")
        except Exception as e:  # noqa: BLE001
            log(f"ERROR: AUTH read failed: {e}")
            return 1

        # Write the exact mailbox value back to AUTH (WRITE_REQ, response=True).
        try:
            resp = await client.write_gatt_char(auth_ch, auth_value, response=True)
            log(f"AUTH write (replayed mailbox value) accepted: response={resp}")
        except Exception as e:  # noqa: BLE001
            log(f"ERROR: AUTH write failed: {e}")
            return 1

        # Write bare 0x06 to COMMAND (WRITE_REQ, response=True) — FETCH_HISTORY.
        try:
            resp = await client.write_gatt_char(command_ch, CMD_FETCH_HISTORY, response=True)
            log(f"COMMAND WRITE: FETCH_HISTORY 06 (response=True) accepted: response={resp}")
        except Exception as e:  # noqa: BLE001
            log(f"ERROR: COMMAND write 06 failed: {e}")
            return 1

        # Capture 60 seconds, logging every notification.
        log(f"Starting {CAPTURE_SECONDS:.0f}s notification capture ...")
        loop = asyncio.get_running_loop()
        deadline = loop.time() + CAPTURE_SECONDS
        while loop.time() < deadline:
            remaining = deadline - loop.time()
            await asyncio.sleep(min(0.25, remaining))

        log(
            f"Capture complete. Notifications={len(capture.events)} "
            f"DATA={len(capture.data_notifications)} "
            f"COMMAND_indications={len(capture.command_indications)}"
        )
        log("--- ALL events (timestamp, size, hex) ---")
        for ts, size, data in capture.events:
            log(f"EVENT size={size} hex={hex_bytes(data)}")
        log("--- DATA notifications ---")
        for ts, size, data in capture.data_notifications:
            log(f"DATA notification size={size} hex={hex_bytes(data)}")
        log("--- COMMAND indications ---")
        for ts, data in capture.command_indications:
            log(f"COMMAND indication size={len(data)} hex={hex_bytes(data)}")

    log("Disconnected.")

    # Save run log (gitignored evidence).
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"auth_replay_reordered_{session_id()}.log"
    log_path.write_text("\n".join(run_log) + "\n", encoding="utf-8")
    print(f"Run log: {log_path}")

    # Report.
    if capture.data_notifications:
        print(
            f"HISTORY FLOWED: {len(capture.data_notifications)} DATA notification(s) "
            f"captured during the {CAPTURE_SECONDS:.0f}s window."
        )
    else:
        print(
            f"NO DATA notifications received; history did NOT flow "
            f"({len(capture.command_indications)} COMMAND indication(s) only)."
        )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
