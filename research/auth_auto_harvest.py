#!/usr/bin/env python3
"""Fully automated AUTH harvest + replay loop, adb-driven.

Per cycle:
  1. adb turns the phone Bluetooth OFF, then ON, and launches the Plume app.
     The app reconnects to the sensor and writes a fresh per-session AUTH
     value (the sensor AUTH mailbox then holds it).
  2. adb turns the phone Bluetooth OFF again, releasing the sensor.
  3. This PC connects, reads the fresh AUTH mailbox value, writes it back,
     subscribes to DATA + COMMAND, then for --capture seconds writes
     ACTIVATE (0x02) every 5 s and FETCH_HISTORY (0x06) every 2 s, logging
     EVERY notification with full hex.
  4. One CSV row per cycle: cycle, utc, mailbox_hex, data_count, indications.

Usage:
    python research/auth_auto_harvest.py <MAC> --cycles 24

Requirements: phone plugged into this PC, USB debugging authorised.
No MAC or auth values are hardcoded. Logs go to research/captures/ (gitignored).
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from bleak import BleakClient

REPO_ROOT = Path(__file__).resolve().parent.parent
CAPTURE_DIR = REPO_ROOT / "research" / "captures"
DEFAULT_ADB = r"D:\platform-tools\adb.exe"

UUID_AUTH = "30390201-4E55-4C10-9DCE-B654F35FDF99"
UUID_COMMAND = "30390101-4E55-4C10-9DCE-B654F35FDF99"
UUID_DATA = "30390102-4E55-4C10-9DCE-B654F35FDF99"

CMD_ACTIVATE = bytes([0x02])  # live-stream keep-alive (R2)
CMD_FETCH = bytes([0x06])     # FETCH_HISTORY (capture-proven)

BT_OFF_WAIT_S = 4.0
BT_ON_WAIT_S = 3.0
SYNC_WAIT_S = 25.0
CAPTURE_S = 60.0
ACTIVATE_PERIOD_S = 5.0
FETCH_PERIOD_S = 2.0
CONNECT_TIMEOUT_S = 15.0


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def adb(args: List[str], adb_path: str, timeout: float = 20.0) -> str:
    proc = subprocess.run(
        [adb_path, *args], capture_output=True, text=True, timeout=timeout
    )
    return (proc.stdout or "") + (proc.stderr or "")


def adb_ok(adb_path: str) -> bool:
    out = adb(["devices"], adb_path)
    return any(line.endswith("\tdevice") for line in out.splitlines())


def find_plume_pkg(adb_path: str) -> Optional[str]:
    out = adb(["shell", "pm", "list", "packages"], adb_path)
    for line in out.splitlines():
        name = line.strip().replace("package:", "")
        if "plume" in name.lower():
            return name
    return None


async def ble_cycle(address: str, log: Callable[[str], None]) -> Tuple[str, int, int]:
    events: List[Tuple[str, bytes]] = []
    counts = {"data": 0, "ind": 0}

    def on_data(char, data):
        counts["data"] += 1
        events.append(("DATA", bytes(data)))

    def on_cmd(char, data):
        counts["ind"] += 1
        events.append(("CMD", bytes(data)))

    async with BleakClient(address, timeout=CONNECT_TIMEOUT_S) as client:
        raw = bytes(await client.read_gatt_char(UUID_AUTH))
        mailbox = raw.hex(" ")
        log(f"  mailbox: {mailbox}")
        await client.write_gatt_char(UUID_AUTH, raw, response=True)
        log("  AUTH write (replayed mailbox value) accepted")
        await client.start_notify(UUID_DATA, on_data)
        await client.start_notify(UUID_COMMAND, on_cmd)
        log("  subscribed DATA + COMMAND")
        start = time.monotonic()
        next_act = start
        next_fetch = start
        while time.monotonic() - start < CAPTURE_S:
            now = time.monotonic()
            if now >= next_act:
                try:
                    await client.write_gatt_char(UUID_COMMAND, CMD_ACTIVATE, response=True)
                except Exception as exc:  # noqa: BLE001 - keep the loop alive
                    log(f"  ACTIVATE write failed: {exc}")
                next_act = now + ACTIVATE_PERIOD_S
            if now >= next_fetch:
                try:
                    await client.write_gatt_char(UUID_COMMAND, CMD_FETCH, response=True)
                except Exception as exc:  # noqa: BLE001 - keep the loop alive
                    log(f"  FETCH write failed: {exc}")
                next_fetch = now + FETCH_PERIOD_S
            await asyncio.sleep(0.2)
        for kind, data in events:
            log(f"  {kind} size={len(data)} hex={data.hex(' ')}")
    return mailbox, counts["data"], counts["ind"]


async def run(address: str, cycles: int, adb_path: str) -> None:
    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    log_path = CAPTURE_DIR / f"auth_auto_{stamp}.log"
    csv_path = CAPTURE_DIR / f"auth_auto_{stamp}.csv"
    log_file = log_path.open("a", encoding="utf-8")

    def log(msg: str) -> None:
        print(msg, flush=True)
        log_file.write(msg + "\n")
        log_file.flush()

    log(f"# auto harvest start {utc()} address={address} cycles={cycles}")
    csv_file = csv_path.open("a", newline="", encoding="utf-8")
    writer = csv.writer(csv_file)
    writer.writerow(["cycle", "utc", "mailbox_hex", "data_count", "indication_count"])
    csv_file.flush()

    for i in range(1, cycles + 1):
        log(f"[{utc()}] === cycle {i}/{cycles} ===")
        try:
            adb(["shell", "svc", "bluetooth", "disable"], adb_path)
            log(f"  phone BT off, waiting {BT_OFF_WAIT_S}s")
            await asyncio.sleep(BT_OFF_WAIT_S)
            adb(["shell", "svc", "bluetooth", "enable"], adb_path)
            log("  phone BT on")
            await asyncio.sleep(BT_ON_WAIT_S)
            pkg = find_plume_pkg(adb_path)
            if pkg:
                adb(["shell", "monkey", "-p", pkg,
                     "-c", "android.intent.category.LAUNCHER", "1"], adb_path)
                log(f"  launched {pkg}")
            else:
                log("  plume package not found; relying on app auto-reconnect")
            log(f"  waiting {SYNC_WAIT_S}s for app sync")
            await asyncio.sleep(SYNC_WAIT_S)
            adb(["shell", "svc", "bluetooth", "disable"], adb_path)
            log(f"  phone BT off again, waiting {BT_OFF_WAIT_S}s")
            await asyncio.sleep(BT_OFF_WAIT_S)
        except Exception as exc:  # noqa: BLE001 - keep the loop alive
            log(f"  adb step failed ({type(exc).__name__}: {exc}); skipping cycle")
            await asyncio.sleep(5)
            continue
        try:
            mailbox, data_count, ind_count = await ble_cycle(address, log)
            writer.writerow([i, utc(), mailbox, data_count, ind_count])
            csv_file.flush()
            if data_count:
                log(f"  *** HISTORY FLOWED: {data_count} DATA notifications ***")
            else:
                log(f"  no history (indications={ind_count})")
        except Exception as exc:  # noqa: BLE001 - keep the loop alive
            log(f"  BLE cycle failed ({type(exc).__name__}: {exc})")
            writer.writerow([i, utc(), "ERROR", 0, 0])
            csv_file.flush()
        await asyncio.sleep(5)

    csv_file.close()
    log(f"[{utc()}] done; results in {csv_path.name}")
    log_file.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="adb-driven AUTH harvest + replay")
    parser.add_argument("address", help="Flow 2 MAC (command line only, never committed)")
    parser.add_argument("--cycles", type=int, default=24, help="number of cycles")
    parser.add_argument("--adb", default=DEFAULT_ADB, help="path to adb.exe")
    args = parser.parse_args()
    if not adb_ok(args.adb):
        print("ERROR: no adb device found. Plug the phone in and authorise USB debugging.")
        return
    try:
        asyncio.run(run(args.address, args.cycles, args.adb))
    except KeyboardInterrupt:
        print("stopped by user", flush=True)


if __name__ == "__main__":
    main()
