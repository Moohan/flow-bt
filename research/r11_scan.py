#!/usr/bin/env python3
"""R11 step 1: scan for the Flow 2 — 4 attempts x 30 s, logging every advertiser.

Logs every advertised device name/address prefix to console (and to a gitignored
log under research/captures/). Matches on name FLOW or the 30390 service prefix.
Nothing secret is recorded.
"""
from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bleak import BleakScanner

LOG_DIR = Path("research/captures")
LOG_DIR.mkdir(parents=True, exist_ok=True)
FLOW_SERVICE_BASE = "30390000-4e55-4c10-9dce-b654f35fdf99"
ATTEMPTS = 4
SCAN_SECONDS = 30.0


async def main() -> int:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    log_path = LOG_DIR / f"r11_scan_{stamp}.log"
    lines: list[str] = []
    found = None
    for attempt in range(1, ATTEMPTS + 1):
        lines.append(
            f"[{datetime.now(timezone.utc).isoformat()}] === "
            f"Scan attempt {attempt}/{ATTEMPTS} ({SCAN_SECONDS:.0f}s) ==="
        )
        print(
            f"=== Scan attempt {attempt}/{ATTEMPTS} ({SCAN_SECONDS:.0f}s) ===",
            flush=True,
        )
        try:
            pairs = await BleakScanner.discover(timeout=SCAN_SECONDS, return_adv=True)
        except Exception as exc:  # noqa: BLE001 (research script)
            msg = f"scan error: {type(exc).__name__}: {exc}"
            lines.append(msg)
            print(msg, flush=True)
            continue
        for d, adv in pairs.values():
            name = d.name or ""
            uuids = [str(u).lower() for u in (adv.service_uuids or [])]
            line = (
                f"  ADV {d.address} name={name!r} rssi={adv.rssi} "
                f"uuids={uuids}"
            )
            lines.append(line)
            print(line, flush=True)
            if FLOW_SERVICE_BASE in uuids or "FLOW" in name.upper():
                found = d
                match_line = f"  >>> MATCH: Flow 2 candidate {d.address}"
                lines.append(match_line)
                print(match_line, flush=True)
    if found is None:
        lines.append(
            f"[{datetime.now(timezone.utc).isoformat()}] NO Flow 2 discovered "
            f"after {ATTEMPTS} attempts."
        )
        print(f"NO Flow 2 discovered after {ATTEMPTS} attempts.", flush=True)
    else:
        lines.append(f"FOUND Flow 2: {found.address}")
        print(f"FOUND Flow 2: {found.address}", flush=True)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Scan log: {log_path}")
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
