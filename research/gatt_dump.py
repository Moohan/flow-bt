#!/usr/bin/env python3
"""
Research script R1: Dump full GATT table and verify authentication on Flow 2 device.

This script is designed to be run on real hardware with a Flow 2 device.
It will:
1. Connect to the device
2. Discover all GATT services and characteristics (full GATT table dump)
3. Verify authentication by writing the AUTH_KEY to the AUTH characteristic
4. Subscribe to the DATA characteristic notifications
5. Send ACTIVATE (0x02) on the COMMAND characteristic to start the live stream
6. Record EVERY notification (timestamp, size, hex) to tests/fixtures/gatt_table.hex
   together with the GATT table dump
7. Disconnect cleanly

Usage:
    python research/gatt_dump.py <device_address> [capture_seconds]

Example:
    python research/gatt_dump.py E4:3D:7F:05:7C:FA 12

Output:
    - tests/fixtures/gatt_table.hex - Full GATT table dump + one notification per line
    - Console output with discovered services/characteristics

Fixture format (tests/fixtures/gatt_table.hex):
    - Comment lines starting with '#' describe the GATT table dump.
    - A line '--- NOTIFICATIONS ---' separates the table from notifications.
    - Each notification is one line:  [ISO8601 ts] SIZE XX XX XX ... (hex, space separated)

Note: This requires bleak and a Bluetooth adapter. Never hardcode a real MAC address
into tests/fixtures/ - the address is passed as a CLI argument only.
"""

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from typing import List, Optional

from bleak import BleakClient
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.service import BleakGATTServiceCollection

from src.flow_bt.constants import (
    AUTH_KEY,
    UUID_AUTH,
    UUID_BATTERY,
    UUID_COMMAND,
    UUID_DATA,
)

FIXTURE_PATH = "tests/fixtures/gatt_table.hex"
ACTIVATE = bytes([0x02])


def hex_line(data: bytes, timestamp: Optional[datetime] = None) -> str:
    """Format bytes as a single hex line: [ts] SIZE hex..hex"""
    ts_prefix = f"[{timestamp.isoformat()}] " if timestamp else ""
    return f"{ts_prefix}{len(data):02d} {data.hex(' ')}"


class GATTDumper:
    """Helper class to dump the GATT table and verify authentication + notifications."""

    def __init__(self, address: str):
        self.address = address
        self.client: Optional[BleakClient] = None
        self.gatt_lines: List[str] = []
        self.notifications: List[str] = []

    async def connect(self) -> None:
        """Connect to the device."""
        print(f"[+] Connecting to {self.address} ...")
        self.client = BleakClient(self.address, timeout=20.0)
        await self.client.connect()
        print("[+] Connected successfully")

    async def disconnect(self) -> None:
        """Disconnect from the device."""
        if self.client and self.client.is_connected:
            print("[+] Disconnecting ...")
            await self.client.disconnect()
            print("[+] Disconnected")

    async def discover_services(self) -> BleakGATTServiceCollection:
        """Discover all services and characteristics and dump the GATT table."""
        print("[+] Discovering services ...")
        services = self.client.services
        services = list(services)
        print(f"[+] Found {len(services)} services")
        self.gatt_lines.append("# GATT TABLE DUMP")
        for svc in services:
            self.gatt_lines.append(f"SERVICE {svc.uuid} handle={svc.handle}")
            for char in svc.characteristics:
                props = ",".join(char.properties)
                self.gatt_lines.append(
                    f"  CHAR {char.uuid} handle={char.handle} properties={props}"
                )
                for desc in char.descriptors:
                    self.gatt_lines.append(
                        f"    DESC {desc.uuid} handle={desc.handle}"
                    )
        return services

    async def authenticate(self) -> bool:
        """Write the 8-byte AUTH_KEY to the AUTH characteristic."""
        assert self.client is not None
        char = self.client.services.get_characteristic(UUID_AUTH)
        if char is None:
            print("[-] AUTH characteristic not found!")
            return False
        # Try write-with-response first, fall back to write-without-response.
        for response in (True, False):
            try:
                await self.client.write_gatt_char(char, AUTH_KEY, response=response)
                print(f"[+] AUTH_KEY written to {UUID_AUTH} (response={response})")
                return True
            except Exception as exc:  # pragma: no cover - hardware dependent
                print(f"[-] AUTH write (response={response}) failed: {exc}")
        return False

    def _make_notification_callback(self):
        """Return a notification callback that records every notification."""

        def callback(
            characteristic: BleakGATTCharacteristic, data: bytearray
        ) -> None:
            ts = datetime.now(timezone.utc)
            line = hex_line(bytes(data), ts)
            self.notifications.append(line)
            print(f"[NOTIFY] {line}")

        return callback

    async def capture_notifications(self, seconds: float) -> None:
        """Subscribe to DATA notifications, send ACTIVATE periodically, capture for `seconds`.

        The Flow 2 uses ACTIVATE (0x02) as a keep-alive every ~5 s, so we re-send it
        periodically instead of only once at the start.
        """
        assert self.client is not None
        data_char = self.client.services.get_characteristic(UUID_DATA)
        if data_char is None:
            print("[-] DATA characteristic not found!")
            return
        await self.client.start_notify(data_char, self._make_notification_callback())
        print(f"[+] Subscribed to DATA notifications {UUID_DATA}")

        command_char = self.client.services.get_characteristic(UUID_COMMAND)
        if command_char is None:
            print("[-] COMMAND characteristic not found!")
            await self.client.stop_notify(data_char)
            return

        stop = asyncio.Event()

        async def keep_alive() -> None:
            while not stop.is_set():
                try:
                    await self.client.write_gatt_char(
                        command_char, ACTIVATE, response=True
                    )
                    print("[+] ACTIVATE (0x02) keep-alive")
                except Exception as exc:  # pragma: no cover - hardware dependent
                    print(f"[-] ACTIVATE keep-alive failed: {exc}")
                    break
                try:
                    await asyncio.wait_for(stop.wait(), timeout=5.0)
                except asyncio.TimeoutError:
                    pass

        keeper = asyncio.create_task(keep_alive())
        try:
            print(f"[+] Capturing notifications for {seconds:.0f} seconds ...")
            await asyncio.sleep(seconds)
        finally:
            stop.set()
            await keeper
            await self.client.stop_notify(data_char)
            print("[+] Stopped DATA notifications")

    def write_fixture(self) -> None:
        """Write the GATT table dump and all notifications to the fixture file."""
        import os

        os.makedirs(os.path.dirname(FIXTURE_PATH), exist_ok=True)
        lines: List[str] = []
        lines.extend(self.gatt_lines)
        lines.append("")
        lines.append("--- NOTIFICATIONS ---")
        lines.extend(self.notifications)
        lines.append("")
        lines.append(f"# Total notifications captured: {len(self.notifications)}")
        with open(FIXTURE_PATH, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        print(f"[+] Wrote fixture {FIXTURE_PATH} ({len(self.notifications)} notifications)")


async def main(address: str, seconds: float) -> int:
    dumper = GATTDumper(address)
    try:
        await dumper.connect()
        await dumper.discover_services()
        ok = await dumper.authenticate()
        if not ok:
            print("[-] Authentication failed - aborting")
            return 1
        await dumper.capture_notifications(seconds)
    finally:
        await dumper.disconnect()
    dumper.write_fixture()
    print("[+] R1 complete")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="R1: GATT dump + auth verification")
    parser.add_argument("address", help="Flow 2 BLE device address")
    parser.add_argument(
        "seconds",
        nargs="?",
        type=float,
        default=12.0,
        help="Notification capture duration in seconds (default: 12)",
    )
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.address, args.seconds)))