#!/usr/bin/env python3
"""
Research script: harvest the Flow 2 AUTH mailbox value and replay it to
trigger a history download on real hardware.

Two modes:

  read   - connect, read the AUTH characteristic once, print the hex value
           with a UTC timestamp, disconnect. Never writes anything.
  replay - connect, read the AUTH mailbox value and log it, write that exact
           value back to AUTH, subscribe to all notifiable/indicatable
           characteristics, write bare 0x06 to COMMAND, capture 60 seconds of
           notifications, disconnect. Saves a run log to research/captures/
           (dated filename). If any DATA notifications arrive, saves them as a
           fixture in tests/fixtures/ (no MAC inside) and reports that history
           flowed.

Research-only script (lives in research/, never in src/). Writes run logs ONLY
to research/captures/ (gitignored). Never records the device MAC address or
any secret value in a committed file. Runtime console output may include the
mailbox value.

Run:  python research/auth_harvest_replay.py {read|replay} [--address <addr>]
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
CAPTURE_SECONDS = 60.0
CONNECT_TIMEOUT = 20.0
LOG_DIR = Path("research/captures")
FIXTURE_DIR = Path("tests/fixtures")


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
        self.events: list[dict] = []  # ts, uuid, handle, size, hex
        self.data_notifications: list[tuple[str, int, bytes]] = []  # ts, size, data
        self.command_indications: list[tuple[str, bytes]] = []

    def record(self, uuid: str, handle: int, data: bytes) -> None:
        ts = now_iso()
        data_bytes = bytes(data)
        self.events.append(
            {"ts": ts, "uuid": uuid, "handle": handle, "size": len(data_bytes), "hex": data_bytes.hex(" ")}
        )
        if uuid.lower() == UUID_DATA.lower():
            self.data_notifications.append((ts, len(data_bytes), data_bytes))
        elif uuid.lower() == UUID_COMMAND.lower():
            self.command_indications.append((ts, data_bytes))

    def fixture_text(self, command_write_ts: str, command_write_hex: str) -> str:
        lines: list[str] = []
        lines.append("# Flow 2 AUTH replay fixture (real hardware capture)")
        lines.append(f"# Session: {session_id()}")
        lines.append(f"# Duration: {CAPTURE_SECONDS:.0f}s")
        lines.append(f"# Notifications captured: {len(self.events)}")
        lines.append(f"# DATA notifications: {len(self.data_notifications)}")
        lines.append(f"# COMMAND indications: {len(self.command_indications)}")
        lines.append("# No device MAC address is recorded in this fixture.")
        lines.append(f"# AUTH mailbox value replayed to AUTH …0201")
        lines.append(f"# COMMAND WRITE: [{command_write_ts}] {command_write_hex}")
        lines.append("--- NOTIFICATIONS ---")
        lines.append("")
        for ev in self.events:
            lines.append(f"[{ev['ts']}] {ev['size']:02d} {ev['hex']}")
        lines.append("")
        lines.append(f"# Total notifications captured: {len(self.events)}")
        lines.append(f"# History DATA notifications: {len(self.data_notifications)}")
        lines.append(f"# Download ended by: capture window exhausted")
        return "\n".join(lines) + "\n"


async def mode_read(address: str) -> int:
    """Connect, read AUTH once, print hex + UTC timestamp, disconnect. Never write."""
    async with BleakClient(address, timeout=CONNECT_TIMEOUT) as client:
        print(f"Connected to {address}.")
        auth_ch = characteristic_by_uuid(client, UUID_AUTH)
        if auth_ch is None:
            print("ERROR: AUTH characteristic …0201 not found.")
            return 1
        value = await client.read_gatt_char(auth_ch)
        print(f"[{now_iso()}] AUTH read len={len(bytes(value))} hex={hex_bytes(bytes(value))}")
    print("Disconnected.")
    return 0


async def mode_replay(address: str) -> int:
    """Connect, read AUTH mailbox, replay it, subscribe, fetch history, capture 60 s."""
    capture = Capture()
    run_log: list[str] = []

    def log(msg: str) -> None:
        line = f"[{now_iso()}] {msg}"
        run_log.append(line)
        print(line)

    log(f"Connecting to {address} ...")
    async with BleakClient(address, timeout=CONNECT_TIMEOUT) as client:
        log("Connected.")
        # 1. Read the AUTH mailbox value.
        auth_ch = characteristic_by_uuid(client, UUID_AUTH)
        if auth_ch is None:
            log("ERROR: AUTH characteristic …0201 not found.")
            return 1
        mailbox = await client.read_gatt_char(auth_ch)
        mailbox_bytes = bytes(mailbox)
        log(f"AUTH mailbox read len={len(mailbox_bytes)} hex={hex_bytes(mailbox_bytes)}")

        # 2. Write that exact value back to AUTH.
        await client.write_gatt_char(auth_ch, mailbox_bytes, response=True)
        log(
            f"AUTH replay write len={len(mailbox_bytes)} "
            f"hex={hex_bytes(mailbox_bytes)} (response=True, accepted)"
        )

        # 3. Subscribe to every notifiable/indicatable characteristic.
        subscribed: list[int] = []
        for service in client.services:
            for ch in service.characteristics:
                props = set(ch.properties)
                if "notify" in props or "indicate" in props:
                    try:
                        await client.start_notify(
                            ch, lambda c, d, h=ch.handle, u=str(ch.uuid): capture.record(u, h, d)
                        )
                        subscribed.append(ch.handle)
                        log(f"Subscribed handle={ch.handle} uuid={str(ch.uuid)} props={sorted(props)}")
                    except Exception as e:  # noqa: BLE001 (research script; log and continue)
                        log(f"Failed to subscribe handle={ch.handle}: {e}")
        log(f"Subscribed to {len(subscribed)} characteristic(s): {subscribed}")

        # 4. Write bare 0x06 to COMMAND (FETCH_HISTORY).
        command_ch = characteristic_by_uuid(client, UUID_COMMAND)
        if command_ch is None:
            log("ERROR: COMMAND characteristic …0101 not found.")
            return 1
        cmd_write_ts = now_iso()
        await client.write_gatt_char(command_ch, CMD_FETCH_HISTORY, response=True)
        log(f"COMMAND WRITE: FETCH_HISTORY 06 (response=True) at {cmd_write_ts}")

        # 5. Capture 60 seconds of notifications.
        log(f"Starting {CAPTURE_SECONDS:.0f}s notification capture ...")
        deadline = asyncio.get_event_loop().time() + CAPTURE_SECONDS
        while asyncio.get_event_loop().time() < deadline:
            remaining = deadline - asyncio.get_event_loop().time()
            await asyncio.sleep(min(0.25, remaining))
        log(
            f"Capture complete. Notifications={len(capture.events)} "
            f"DATA={len(capture.data_notifications)} COMMAND_indications={len(capture.command_indications)}"
        )
        for ts, size, data in capture.data_notifications:
            log(f"DATA notification size={size} hex={hex_bytes(data)}")
    log("Disconnected.")

    # 6. Save run log to research/captures/ (dated filename).
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"auth_replay_{session_id()}.log"
    log_path.write_text("\n".join(run_log) + "\n", encoding="utf-8")
    print(f"Run log: {log_path}")

    # 7. If DATA notifications arrived, save fixture (no MAC) and report history flowed.
    if capture.data_notifications:
        FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
        fixture_path = FIXTURE_DIR / f"history_replay_{session_id()}.hex"
        fixture_path.write_text(
            capture.fixture_text(cmd_write_ts, CMD_FETCH_HISTORY.hex(" ")), encoding="utf-8"
        )
        print(
            f"HISTORY FLOWED: {len(capture.data_notifications)} DATA notification(s) captured. "
            f"Fixture: {fixture_path}"
        )
    else:
        print("NO DATA notifications received; history did not flow. No fixture saved.")

    return 0


async def main() -> int:
    parser = argparse.ArgumentParser(
        description="Harvest and replay the Flow 2 AUTH mailbox value on real hardware."
    )
    parser.add_argument("mode", choices=["read", "replay"], help="read | replay")
    parser.add_argument("--address", help="Flow 2 BLE device address (scanned if omitted)")
    args = parser.parse_args()

    address = args.address
    if address is None:
        device = await find_flow_device()
        if device is None:
            print("No Flow 2 device found in range. Pass --address <addr>.")
            return 1
        address = device.address
        print(f"Found Flow 2: {address}")

    if args.mode == "read":
        return await mode_read(address)
    return await mode_replay(address)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
