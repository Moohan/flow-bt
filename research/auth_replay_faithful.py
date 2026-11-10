#!/usr/bin/env python3
"""
Research script: faithfully reproduce the Plume app's history-download session
sequence on real hardware, using the app-written AUTH mailbox value in place of
the app's per-session AUTH write.

Sequence (per docs/research/app-session-sequence.md, reconstructed from
research/captures/plume_app_full_20261109.btsnoop):
  1. connect to the Flow 2
  2. read the AUTH mailbox (8 bytes; the value the app last wrote during sync)
  3. write that exact value back to AUTH (WRITE_REQ, response=True)
  4. subscribe to DATA notifications (CCCD) and COMMAND indications (CCCD)
  5. write bare 0x06 to COMMAND (WRITE_REQ, response=True) — FETCH_HISTORY
  6. re-write 0x06 every ~2 s during capture to paginate (matches the app's
     repeated 0x06 writes)
  7. capture 60 s of notifications, log every one (timestamp, size, hex)
  8. clean disconnect

This is research-only (lives in research/, never in src/). Run logs go ONLY to
research/captures/ (gitignored). No MAC address or secret value is written to a
committed file; runtime console output may include the mailbox value.

Usage:
    python research/auth_replay_faithful.py [--address <addr>]

Before running: the user must sync the Plume app so the AUTH mailbox holds a
fresh value. The script prints a clear instruction, then waits 60 seconds before
connecting (giving the app time to stream and the mailbox to refresh).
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

FLOW_SERVICE_BASE = "30390000-4E55-4C10-9DCE-B654F35FDF99"
PRECONNECT_WAIT_SECONDS = 60.0   # time for the user to sync the app first
CAPTURE_SECONDS = 60.0           # notification capture window
PAGINATE_INTERVAL = 2.0          # re-write 0x06 every ~2 s (app cadence)
CONNECT_TIMEOUT = 20.0
LOG_DIR = Path("research/captures")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def session_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")


def hex_bytes(data: bytes) -> str:
    return data.hex(" ")


async def find_flow_device() -> object | None:
    """Scan for the Flow 2 (advertises the custom service or a FLOW- name)."""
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
        self.events: list[dict] = []
        self.data_notifications: list[tuple[str, int, bytes]] = []
        self.command_indications: list[tuple[str, bytes]] = []

    def record(self, uuid: str, handle: int, data: bytes) -> None:
        ts = now_iso()
        data_bytes = bytes(data)
        self.events.append(
            {
                "ts": ts,
                "uuid": uuid,
                "handle": handle,
                "size": len(data_bytes),
                "hex": hex_bytes(data_bytes),
            }
        )
        if str(uuid).lower() == UUID_DATA.lower():
            self.data_notifications.append((ts, len(data_bytes), data_bytes))
        elif str(uuid).lower() == UUID_COMMAND.lower():
            self.command_indications.append((ts, data_bytes))


async def _record_safe(capture: Capture, uuid: str, handle: int, data: bytes) -> None:
    """start_notify callback wrapper (bleak calls it on the event loop)."""
    capture.record(uuid, handle, data)


async def mode_faithful_replay(address: str | None) -> int:
    # 0. Print the user instruction, then wait before connecting.
    print("=" * 70)
    print("ACTION REQUIRED before this script connects:")
    print("  1. Open the Plume app on the phone and wait for it to stream/sync,")
    print("     so the Flow 2's AUTH mailbox holds a FRESH app-written value.")
    print("  2. Keep the Flow 2 powered on and in range of this PC's dongle.")
    print(f"  3. This script will connect in {PRECONNECT_WAIT_SECONDS:.0f} seconds ...")
    print("=" * 70)
    for remaining in range(int(PRECONNECT_WAIT_SECONDS), 0, -5):
        print(f"   connecting in {remaining} s ...")
        await asyncio.sleep(5)
    print("   connecting now.")

    # 1. Find + connect.
    device_address = address
    if device_address is None:
        device = await find_flow_device()
        if device is None:
            print("No Flow 2 device found in range. Pass --address <addr>.")
            return 1
        device_address = device.address
        print(f"Found Flow 2: {device_address}")

    run_log: list[str] = []

    def log(msg: str) -> None:
        line = f"[{now_iso()}] {msg}"
        print(line)
        run_log.append(line)

    log(f"Connecting to {device_address} ...")
    async with BleakClient(device_address, timeout=CONNECT_TIMEOUT) as client:
        log("Connected.")

        # 2. Read the AUTH mailbox (fresh app-written value).
        auth_ch = characteristic_by_uuid(client, UUID_AUTH)
        if auth_ch is None:
            log("ERROR: AUTH characteristic …0201 not found.")
            return 1
        mailbox = bytes(await client.read_gatt_char(auth_ch))
        log(f"AUTH mailbox read len={len(mailbox)} hex={hex_bytes(mailbox)}")

        # 3. Write the exact mailbox value back to AUTH (WRITE_REQ, response=True).
        await client.write_gatt_char(auth_ch, mailbox, response=True)
        log(
            f"AUTH faithful write len={len(mailbox)} hex={hex_bytes(mailbox)} "
            "(response=True, accepted)"
        )

        # 4. Subscribe to DATA (notify) and COMMAND (indicate) before any
        #    history command (CCCD writes via start_notify, response=True).
        capture = Capture()
        subscribed: list[int] = []
        for ch_uuid in (UUID_COMMAND, UUID_DATA):
            ch = characteristic_by_uuid(client, ch_uuid)
            if ch is None:
                log(f"ERROR: characteristic {ch_uuid} not found.")
                return 1
            try:
                await client.start_notify(
                    ch,
                    lambda c, d, h=ch.handle, u=str(ch.uuid): asyncio.create_task(
                        _record_safe(capture, u, h, d)
                    ),
                )
                subscribed.append(ch.handle)
                log(f"Subscribed handle={ch.handle} uuid={str(ch.uuid)}")
            except Exception as e:  # noqa: BLE001 (research script; log and continue)
                log(f"Failed to subscribe handle={ch.handle}: {e}")
        log(f"Subscribed to {len(subscribed)} characteristic(s): {subscribed}")

        # 5. Write bare 0x06 to COMMAND (FETCH_HISTORY, WRITE_REQ, response=True).
        command_ch = characteristic_by_uuid(client, UUID_COMMAND)
        if command_ch is None:
            log("ERROR: COMMAND characteristic …0101 not found.")
            return 1
        await client.write_gatt_char(command_ch, CMD_FETCH_HISTORY, response=True)
        cmd_write_ts = now_iso()
        log(f"COMMAND WRITE: FETCH_HISTORY 06 (response=True) at {cmd_write_ts}")

        # 6. Capture 60 s, re-writing 0x06 every ~2 s to paginate (app cadence).
        log(
            f"Starting {CAPTURE_SECONDS:.0f}s notification capture "
            f"(pagination write every {PAGINATE_INTERVAL:.0f}s) ..."
        )
        loop = asyncio.get_running_loop()
        deadline = loop.time() + CAPTURE_SECONDS
        next_paginate = loop.time() + PAGINATE_INTERVAL
        while loop.time() < deadline:
            remaining = deadline - loop.time()
            await asyncio.sleep(min(0.25, remaining))
            if loop.time() >= next_paginate and loop.time() < deadline:
                try:
                    await client.write_gatt_char(
                        command_ch, CMD_FETCH_HISTORY, response=True
                    )
                    log(f"pagination WRITE: FETCH_HISTORY 06 (response=True) at {now_iso()}")
                except Exception as e:  # noqa: BLE001
                    log(f"pagination write failed: {e}")
                next_paginate += PAGINATE_INTERVAL

        log(
            f"Capture complete. Notifications={len(capture.events)} "
            f"DATA={len(capture.data_notifications)} "
            f"COMMAND_indications={len(capture.command_indications)}"
        )
        for ts, size, data in capture.data_notifications:
            log(f"DATA notification size={size} hex={hex_bytes(data)}")
        for ts, data in capture.command_indications:
            log(f"COMMAND indication size={len(data)} hex={hex_bytes(data)}")
    log("Disconnected.")

    # 7. Save run log.
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"auth_replay_faithful_{session_id()}.log"
    log_path.write_text("\n".join(run_log) + "\n", encoding="utf-8")
    print(f"Run log: {log_path}")

    # 8. Report.
    if capture.data_notifications:
        print(
            f"HISTORY FLOWED: {len(capture.data_notifications)} DATA notification(s) captured "
            f"during the {CAPTURE_SECONDS:.0f}s window."
        )
    else:
        print(
            f"NO DATA notifications received; history did NOT flow "
            f"({len(capture.command_indications)} COMMAND indication(s) only)."
        )
    return 0


async def main() -> int:
    parser = argparse.ArgumentParser(
        description="Faithfully replay the Plume app history-download sequence on real hardware."
    )
    parser.add_argument("--address", help="Flow 2 BLE device address (scanned if omitted)")
    args = parser.parse_args()
    return await mode_faithful_replay(args.address)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))


