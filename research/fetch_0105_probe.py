#!/usr/bin/env python3
"""
Research script: decisive probe of whether the Flow 2 history download is
triggered by writing `01 05 00` to COMMAND, with and without first writing the
static AUTH_KEY to AUTH.

Run both variants in ONE execution against real hardware (dongle on this PC,
sensor free, phone Bluetooth off):

  Variant A: connect -> subscribe DATA notify + COMMAND indicate ->
             write static AUTH_KEY (flow_bt.constants.AUTH_KEY) to AUTH ->
             write 01 05 00 to COMMAND -> capture 60 s, logging every
             notification (timestamp, size, hex) -> save DATA notifications as
             a fixture in tests/fixtures/ (no MAC inside) -> disconnect.

  Variant B: fresh connection -> subscribe DATA notify + COMMAND indicate ->
             NO auth write -> write 01 05 00 to COMMAND ->
             capture 60 s, same logging -> save DATA fixture if any ->
             disconnect.

Reports DATA counts for both variants at the end.

This is research-only (lives in research/, never in src/). Run logs go ONLY to
research/captures/ (gitignored). The device address is passed via --address or
discovered by scanning; it is never recorded in a committed fixture. Runtime
console output may include auth-related metadata but never secret bytes.

Usage:
    python research/fetch_0105_probe.py [--address <addr>] [--capture-seconds 60]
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
    AUTH_KEY,
    UUID_AUTH,
    UUID_COMMAND,
    UUID_DATA,
)

FLOW_SERVICE_BASE = "30390000-4E55-4C10-9DCE-B654F35FDF99"
CAPTURE_SECONDS_DEFAULT = 60.0
CONNECT_TIMEOUT = 20.0
INTER_VARIANT_GAP_SECONDS = 2.0
LOG_DIR = Path("research/captures")
FIXTURE_DIR = Path("tests/fixtures")

# The command under test: 01 05 00 (NOT the bare 0x06 currently in
# constants.py, which was derived from truncated capture records).
FETCH_0105: bytes = bytes([0x01, 0x05, 0x00])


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
        self.events: list[tuple[str, int, str, bytes]] = []  # ts, size, uuid, data
        self.data_notifications: list[tuple[str, int, bytes]] = []
        self.command_indications: list[tuple[str, bytes]] = []

    def record(self, uuid: str, data: bytes) -> None:
        ts = now_iso()
        data_bytes = bytes(data)
        self.events.append((ts, len(data_bytes), uuid, data_bytes))
        if uuid.lower() == UUID_DATA.lower():
            self.data_notifications.append((ts, len(data_bytes), data_bytes))
        elif uuid.lower() == UUID_COMMAND.lower():
            self.command_indications.append((ts, data_bytes))

    def fixture_text(
        self,
        variant: str,
        write_auth: bool,
        command_write_ts: str | None,
        gatt_lines: list[str],
    ) -> str:
        """Render a tests/fixtures/*.hex file. Never contains a MAC address."""
        lines: list[str] = []
        lines.append(f"# FETCH_0105 PROBE — Variant {variant}")
        lines.append(f"# Session: {session_id()}")
        lines.append(
            "# Device address: passed via CLI/scanned (not recorded in fixture)"
        )
        lines.append(
            "# Auth write to AUTH: "
            f"{'AUTH_KEY (static, 8 bytes)' if write_auth else 'none (no auth write)'}"
        )
        lines.append(
            "# Command: FETCH_0105 010500 written to COMMAND …0101 (response=True)"
        )
        lines.append("# Keep-alive during capture: disabled")
        lines.append("")
        lines.append("# GATT SERVICES (relevant characteristics)")
        lines.extend(gatt_lines)
        if command_write_ts is not None:
            lines.append(
                f"# COMMAND WRITE: [{command_write_ts}] {hex_bytes(FETCH_0105)}"
            )
        lines.append("")
        lines.append("--- NOTIFICATIONS ---")
        lines.append("")
        for ts, size, _uuid, data in self.events:
            lines.append(f"[{ts}] {size:02d} {hex_bytes(data)}")
        lines.append("")
        lines.append(f"# Total DATA notifications captured: {len(self.data_notifications)}")
        if self.data_notifications:
            sizes = [size for _ts, size in self.data_notifications]
            lines.append(f"# Max DATA notification size observed: {max(sizes)}")
        else:
            lines.append("# Max DATA notification size observed: n/a (no DATA notifications)")
        if command_write_ts is not None:
            lines.append(f"# Command write at: {command_write_ts}")
        lines.append("# Download ended by: capture window exhausted")
        lines.append("")
        return "\n".join(lines) + "\n"


async def run_variant(
    variant: str, address: str, capture_seconds: float, write_auth: bool
) -> Capture:
    """Run one variant and return its capture. Always returns a Capture."""
    capture = Capture()
    log_lines: list[str] = []

    def log(msg: str) -> None:
        line = f"[{now_iso()}] [{variant}] {msg}"
        print(line)
        log_lines.append(line)

    try:
        async with BleakClient(address, timeout=CONNECT_TIMEOUT) as client:
            log(f"Connected: {client.is_connected}")
            data_ch = characteristic_by_uuid(client, UUID_DATA)
            command_ch = characteristic_by_uuid(client, UUID_COMMAND)
            auth_ch = characteristic_by_uuid(client, UUID_AUTH)
            missing = [
                name
                for name, ch in (
                    ("DATA", data_ch),
                    ("COMMAND", command_ch),
                    ("AUTH", auth_ch),
                )
                if ch is None
            ]
            if missing:
                log(f"ERROR: characteristics not found: {missing}")
                return capture

            gatt_lines = [
                f"  CHAR {UUID_COMMAND} handle={command_ch.handle} "
                f"properties=indicate,write svc=30390100-4e55-4c10-9dce-b654f35fdf99",
                f"  CHAR {UUID_DATA} handle={data_ch.handle} "
                f"properties=notify svc=30390100-4e55-4c10-9dce-b654f35fdf99",
                f"  CHAR {UUID_AUTH} handle={auth_ch.handle} "
                f"properties=write,read svc=30390200-4e55-4c10-9dce-b654f35fdf99",
            ]
            log(
                f"Characteristics: DATA={data_ch.handle} "
                f"COMMAND={command_ch.handle} AUTH={auth_ch.handle}"
            )

            # Subscribe FIRST: DATA notify + COMMAND indicate.
            def make_handler(uuid: str):
                def handler(_char: object, data: bytearray) -> None:
                    capture.record(uuid, bytes(data))

                return handler

            await client.start_notify(data_ch, make_handler(UUID_DATA))
            log(f"Subscribed DATA notify handle={data_ch.handle}")
            await client.start_notify(command_ch, make_handler(UUID_COMMAND))
            log(f"Subscribed COMMAND indicate handle={command_ch.handle}")

            # Optional static AUTH_KEY write (Variant A only).
            if write_auth:
                await client.write_gatt_char(auth_ch, AUTH_KEY, response=True)
                log(f"AUTH WRITE: AUTH_KEY ({len(AUTH_KEY)} bytes) response=True")
            else:
                log("AUTH WRITE: skipped (Variant B: no auth write)")

            # Write 01 05 00 to COMMAND.
            cmd_write_ts = now_iso()
            await client.write_gatt_char(command_ch, FETCH_0105, response=True)
            log(f"COMMAND WRITE: FETCH_0105 010500 response=True at {cmd_write_ts}")

            # Capture window: log every notification.
            log(f"Starting {capture_seconds:.0f}s notification capture ...")
            loop = asyncio.get_running_loop()
            deadline = loop.time() + capture_seconds
            while loop.time() < deadline:
                remaining = deadline - loop.time()
                await asyncio.sleep(min(0.25, remaining))

            log(
                f"Capture complete. Notifications={len(capture.events)} "
                f"DATA={len(capture.data_notifications)} "
                f"COMMAND_indications={len(capture.command_indications)}"
            )
            log("--- ALL events (timestamp, size, hex) ---")
            for ts, size, uuid, data in capture.events:
                log(f"EVENT size={size} uuid={uuid} hex={hex_bytes(data)}")
            log("--- DATA notifications ---")
            for ts, size, data in capture.data_notifications:
                log(f"DATA notification size={size} hex={hex_bytes(data)}")
            log("--- COMMAND indications ---")
            for ts, data in capture.command_indications:
                log(f"COMMAND indication size={len(data)} hex={hex_bytes(data)}")

        log("Disconnected.")
    except Exception as exc:  # noqa: BLE001 (research script; never abort variant B)
        log(f"ERROR: variant failed with {type(exc).__name__}: {exc}")

    # Save run log (gitignored evidence; no MAC/secret bytes in content).
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"fetch_0105_probe_{variant}_{session_id()}.log"
    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    print(f"Run log: {log_path}")

    # Save DATA fixture (no MAC inside) if any DATA notifications arrived.
    if capture.data_notifications:
        FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
        fixture_path = FIXTURE_DIR / f"fetch_0105_variant{variant}_{session_id()}.hex"
        fixture_path.write_text(
            capture.fixture_text(variant, write_auth, cmd_write_ts, gatt_lines),
            encoding="utf-8",
        )
        print(
            f"Fixture: {fixture_path} ({len(capture.data_notifications)} DATA notification(s))"
        )
    else:
        print(f"Variant {variant}: no DATA notifications; no fixture saved.")

    return capture


async def main() -> int:
    parser = argparse.ArgumentParser(
        description="Probe whether 01 05 00 to COMMAND triggers Flow 2 history DATA, with and without AUTH_KEY."
    )
    parser.add_argument("--address", help="Flow 2 BLE device address (scanned if omitted)")
    parser.add_argument(
        "--capture-seconds",
        type=float,
        default=CAPTURE_SECONDS_DEFAULT,
        help=f"Notification capture duration per variant in seconds (default: {CAPTURE_SECONDS_DEFAULT})",
    )
    args = parser.parse_args()

    address = args.address
    if address is None:
        device = await find_flow_device()
        if device is None:
            print("No Flow 2 device found in range. Pass --address <addr>.")
            return 1
        address = device.address
        print(f"Found Flow 2: {address}")

    print(
        f"=== Variant A: subscribe -> AUTH_KEY write -> 01 05 00 -> "
        f"{args.capture_seconds:.0f}s capture ==="
    )
    cap_a = await run_variant("A", address, args.capture_seconds, write_auth=True)

    print(
        f"=== Variant B: fresh connection, subscribe -> NO auth -> 01 05 00 -> "
        f"{args.capture_seconds:.0f}s capture ==="
    )
    await asyncio.sleep(INTER_VARIANT_GAP_SECONDS)
    cap_b = await run_variant("B", address, args.capture_seconds, write_auth=False)

    print("=== RESULT ===")
    print(
        f"Variant A (AUTH_KEY + 01 05 00): {len(cap_a.data_notifications)} DATA notification(s)"
    )
    print(
        f"Variant B (no auth + 01 05 00):  {len(cap_b.data_notifications)} DATA notification(s)"
    )
    if cap_a.data_notifications or cap_b.data_notifications:
        print("CONCLUSION: 01 05 00 triggers history DATA notifications on this hardware.")
    else:
        print("CONCLUSION: 01 05 00 did NOT produce DATA notifications in either variant.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))