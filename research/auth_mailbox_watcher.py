#!/usr/bin/env python3
"""AUTH mailbox watcher: sample the Flow 2 auth value over time.

Reads the AUTH characteristic every --interval seconds for --hours hours and
records value changes with UTC timestamps. Goal: collect app-written
per-session auth values to test whether they are time-derived.

Connect failures are logged too: the sensor serves one connection at a time,
so a failed connect usually means the Plume app was connected at that moment.

Usage:
    python research/auth_mailbox_watcher.py <MAC> --hours 4

The MAC is a command-line argument on purpose: no MAC is hardcoded or
committed. Output: research/captures/mailbox_watch_<stamp>.csv and .log.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Set

from bleak import BleakClient, BleakScanner

REPO_ROOT = Path(__file__).resolve().parent.parent
CAPTURE_DIR = REPO_ROOT / "research" / "captures"
UUID_AUTH = "30390201-4E55-4C10-9DCE-B654F35FDF99"
FLOW_NAME_PREFIX = "FLOW"
CONNECT_TIMEOUT_S = 10.0
SCAN_TIMEOUT_S = 8.0


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def find_flow() -> Optional[str]:
    devices = await BleakScanner.discover(timeout=SCAN_TIMEOUT_S)
    for d in devices:
        if d.name and d.name.upper().startswith(FLOW_NAME_PREFIX):
            return d.address
    return None


async def read_mailbox(address: str) -> str:
    async with BleakClient(address, timeout=CONNECT_TIMEOUT_S) as client:
        val = await client.read_gatt_char(UUID_AUTH)
        return bytes(val).hex(" ")


async def watch(address: Optional[str], hours: float, interval: float) -> None:
    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    csv_path = CAPTURE_DIR / f"mailbox_watch_{stamp}.csv"
    log_path = CAPTURE_DIR / f"mailbox_watch_{stamp}.log"
    log_file = log_path.open("a", encoding="utf-8")

    def log(msg: str) -> None:
        print(msg, flush=True)
        log_file.write(msg + "\n")
        log_file.flush()

    log(f"# watcher start {utc()} address={address or 'scan'} hours={hours} interval={interval}s")
    csv_file = csv_path.open("a", newline="", encoding="utf-8")
    writer = csv.writer(csv_file)
    writer.writerow(["observed_utc", "value_hex"])
    csv_file.flush()

    last_value: Optional[str] = None
    seen: Set[str] = set()
    deadline = time.monotonic() + hours * 3600.0
    poll = 0
    while time.monotonic() < deadline:
        poll += 1
        try:
            if address is None:
                address = await find_flow()
                if address is None:
                    log(f"[{utc()}] poll {poll}: no Flow found in scan")
                    await asyncio.sleep(interval)
                    continue
            value = await read_mailbox(address)
        except Exception as exc:  # noqa: BLE001 - long-running watcher must survive
            log(f"[{utc()}] poll {poll}: connect/read FAILED ({type(exc).__name__}: {exc})")
            await asyncio.sleep(interval)
            continue
        seen.add(value)
        if value != last_value:
            log(f"[{utc()}] poll {poll}: VALUE CHANGE -> {value}")
            writer.writerow([utc(), value])
            csv_file.flush()
            last_value = value
        else:
            log(f"[{utc()}] poll {poll}: unchanged")
        await asyncio.sleep(interval)

    log(f"# watcher end {utc()} polls={poll} distinct_values={len(seen)}")
    csv_file.close()
    log_file.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Flow 2 AUTH mailbox watcher")
    parser.add_argument("address", nargs="?", default=None, help="Flow 2 MAC; omit to scan each poll")
    parser.add_argument("--hours", type=float, default=4.0, help="how long to run")
    parser.add_argument("--interval", type=float, default=120.0, help="seconds between polls")
    args = parser.parse_args()
    try:
        asyncio.run(watch(args.address, args.hours, args.interval))
    except KeyboardInterrupt:
        print("stopped by user", flush=True)


if __name__ == "__main__":
    main()
