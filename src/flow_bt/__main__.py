"""CLI entry point for Flow BT."""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from bleak import BleakScanner

from flow_bt.client import Flow2Client
from flow_bt.protocol import HistoryRecord, parse_history_records

logger = logging.getLogger(__name__)


async def discover() -> None:
    """Discover Flow devices."""
    print("Searching for Flow devices...")
    devices = await BleakScanner.discover()
    flow_devices = [d for d in devices if d.name and "FLOW" in d.name.upper()]

    if not flow_devices:
        print("No Flow devices found.")
        return

    print(f"Found {len(flow_devices)} Flow device(s):")
    for i, device in enumerate(flow_devices, 1):
        print(f"{i}. {device.name} ({device.address})")


async def read_live(address: str, duration: int) -> None:
    """Read live data for a duration."""
    client = Flow2Client(address)

    def on_data(msg_type: str, payload: float | bytes | None) -> None:
        if msg_type == "live":
            assert isinstance(payload, float)
            print(f"PM2.5: {payload:.2f} µg/m³")

    try:
        await client.connect()
        await client.start_stream(on_data)
        print(f"Streaming live data for {duration} seconds... (Ctrl+C to stop)")
        await asyncio.sleep(duration)
    except KeyboardInterrupt:
        # Gracefully handle interruption
        print("\nStreaming interrupted by user.")
    finally:
        await client.disconnect()


async def read_history(address: str, out: str) -> None:
    """Download history from a device and write it to CSV or JSON.

    Connects, authenticates, subscribes to DATA + COMMAND, triggers a history
    download (01 05 00 FETCH_HISTORY), waits for silence-based termination, then
    parses the reassembled history stream into :class:`HistoryRecord`s and
    writes them to *out* (``.csv`` or ``.json``).

    Args:
        address: Bluetooth MAC address of the Flow 2 device.
        out: Output file path. Suffix ``.json`` writes JSON; anything else
            writes CSV.
    """
    client = Flow2Client(address)
    history_data: bytearray = bytearray()

    def on_data(msg_type: str, payload: object) -> None:
        nonlocal history_data
        if msg_type == "history" and isinstance(payload, (bytes, bytearray)):
            # Keep the latest delivery: fetch_history() sends the complete
            # reassembled buffer as the final callback.
            history_data = bytearray(payload)

    try:
        await client.connect()
        await client.start_stream(on_data)
        await client.fetch_history()
    finally:
        await client.disconnect()

    if not history_data:
        print("No history data received from device.")
        return

    records: list[HistoryRecord] = parse_history_records(bytes(history_data))
    if not records:
        print("No history records could be parsed from the received data.")
        return

    print(f"Parsed {len(records)} history records from {len(history_data)} bytes.")

    out_path = Path(out)
    if out_path.suffix.lower() == ".json":
        _write_json(records, out_path)
    else:
        _write_csv(records, out_path)

    print(f"History written to {out_path}")


def _write_csv(records: list[HistoryRecord], out_path: Path) -> None:
    """Write history records to a CSV file."""
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "offset",
                "record_type",
                "timestamp",
                "timestamp_iso",
                "value",
                "extra_hex",
            ]
        )
        for r in records:
            ts_iso = (
                datetime.fromtimestamp(r.timestamp, tz=timezone.utc).isoformat()
                if r.timestamp
                else ""
            )
            writer.writerow(
                [
                    r.offset,
                    f"0x{r.record_type:02x}",
                    r.timestamp,
                    ts_iso,
                    f"{r.value:.6f}",
                    r.extra.hex(),
                ]
            )


def _write_json(records: list[HistoryRecord], out_path: Path) -> None:
    """Write history records to a JSON file."""
    data = []
    for r in records:
        ts_iso = (
            datetime.fromtimestamp(r.timestamp, tz=timezone.utc).isoformat()
            if r.timestamp
            else ""
        )
        data.append(
            {
                "offset": r.offset,
                "record_type": r.record_type,
                "record_type_hex": f"0x{r.record_type:02x}",
                "timestamp": r.timestamp,
                "timestamp_iso": ts_iso,
                "value": r.value,
                "extra_hex": r.extra.hex(),
            }
        )
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def main() -> None:
    """Main CLI entry point."""
    # Configure logging at runtime, not import time
    logging.basicConfig(level=logging.ERROR)

    parser = argparse.ArgumentParser(description="Flow BT CLI tool")
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Discover command
    subparsers.add_parser("discover", help="Discover nearby Flow devices")

    # Read command
    read_parser = subparsers.add_parser("read", help="Read live data from a device")
    read_parser.add_argument("address", help="MAC address or UUID of the device")
    read_parser.add_argument(
        "--duration", type=int, default=30, help="Duration to stream data in seconds"
    )

    # History command
    history_parser = subparsers.add_parser(
        "history", help="Download history from a device to CSV/JSON"
    )
    history_parser.add_argument("address", help="MAC address or UUID of the device")
    history_parser.add_argument(
        "--out",
        required=True,
        help="Output file path (.json for JSON, anything else for CSV)",
    )

    args = parser.parse_args()

    if args.command == "discover":
        asyncio.run(discover())
    elif args.command == "read":
        asyncio.run(read_live(args.address, args.duration))
    elif args.command == "history":
        asyncio.run(read_history(args.address, args.out))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()