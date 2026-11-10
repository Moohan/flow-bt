#!/usr/bin/env python3
"""Morning history probe: 01 05 00 with accumulated unsynced records.

Run BEFORE any Plume app sync. Two variants in one execution:
  A: connect, subscribe, AUTH_KEY write, 01 05 00, capture 60 s
  C: fresh connect, subscribe, AUTH_KEY write, 01 05 00, then ACTIVATE 02
     every 5 s during the capture (mirrors the app behaviour)
Logs every notification with hex. Fixtures saved (no MAC) if DATA arrives.

Usage: python research/morning_history_probe.py <MAC>
"""
from __future__ import annotations

import argparse
import asyncio
import time
from datetime import datetime, timezone
from pathlib import Path

from bleak import BleakClient

from flow_bt.constants import AUTH_KEY

REPO_ROOT = Path(__file__).resolve().parent.parent
CAPTURE_DIR = REPO_ROOT / "research" / "captures"
FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures"

UUID_AUTH = "30390201-4E55-4C10-9DCE-B654F35FDF99"
UUID_COMMAND = "30390101-4E55-4C10-9DCE-B654F35FDF99"
UUID_DATA = "30390102-4E55-4C10-9DCE-B654F35FDF99"

CMD_ACTIVATE = bytes([0x02])
CMD_FETCH_0105 = bytes([0x01, 0x05, 0x00])

CAPTURE_S = 60.0
ACTIVATE_PERIOD_S = 5.0
CONNECT_TIMEOUT_S = 15.0


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def run_variant(label: str, address: str, log, use_activate: bool) -> int:
    events = []
    counters = {"data": 0, "cmd": 0}

    def on_notify(char, data) -> None:
        b = bytes(data)
        kind = "DATA" if str(char.uuid).lower() == UUID_DATA.lower() else "CMD"
        counters["data" if kind == "DATA" else "cmd"] += 1
        events.append((kind, b))

    async with BleakClient(address, timeout=CONNECT_TIMEOUT_S) as client:
        data_ch = client.services.get_characteristic(UUID_DATA)
        cmd_ch = client.services.get_characteristic(UUID_COMMAND)
        auth_ch = client.services.get_characteristic(UUID_AUTH)
        log(f"[{label}] connected; DATA={data_ch.handle} CMD={cmd_ch.handle}")
        await client.start_notify(data_ch, on_notify)
        await client.start_notify(cmd_ch, on_notify)
        await client.write_gatt_char(auth_ch, AUTH_KEY, response=True)
        log(f"[{label}] AUTH_KEY written")
        await client.write_gatt_char(cmd_ch, CMD_FETCH_0105, response=True)
        log(f"[{label}] 01 05 00 written at {utc()}")
        start = time.monotonic()
        next_act = start + ACTIVATE_PERIOD_S
        while time.monotonic() - start < CAPTURE_S:
            if use_activate and time.monotonic() >= next_act:
                try:
                    await client.write_gatt_char(cmd_ch, CMD_ACTIVATE, response=True)
                except Exception as exc:  # noqa: BLE001 - keep capture alive
                    log(f"[{label}] ACTIVATE failed: {exc}")
                next_act += ACTIVATE_PERIOD_S
            await asyncio.sleep(0.2)
        for kind, b in events:
            log(f"[{label}] {kind} size={len(b)} hex={b.hex(' ')}")
        log(f"[{label}] done: DATA={counters['data']} CMD={counters['cmd']}")
    return counters["data"]


async def main_async(address: str, log) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    results = {}
    results["A"] = await run_variant("A_no_activate", address, log, use_activate=False)
    await asyncio.sleep(5)
    results["C"] = await run_variant("C_with_activate", address, log, use_activate=True)
    for name, count in results.items():
        if count:
            FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
            src = CAPTURE_DIR / f"morning_probe_{name}_{stamp}.log"
            log(f"VARIANT {name}: HISTORY FLOWED ({count} DATA notifications)")
            log(f"(see {src} for hex; fixture extraction is a follow-up task)")
        else:
            log(f"VARIANT {name}: no history")


def main() -> None:
    parser = argparse.ArgumentParser(description="morning history probe")
    parser.add_argument("address", help="Flow 2 MAC (command line only)")
    args = parser.parse_args()
    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    log_path = CAPTURE_DIR / f"morning_probe_{stamp}.log"
    log_file = log_path.open("a", encoding="utf-8")

    def log(msg: str) -> None:
        print(msg, flush=True)
        log_file.write(msg + "\n")
        log_file.flush()

    try:
        asyncio.run(main_async(args.address, log))
    except KeyboardInterrupt:
        print("stopped", flush=True)
    log_file.close()


if __name__ == "__main__":
    main()
