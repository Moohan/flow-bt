#!/usr/bin/env python3
"""Quick discovery scan for the Flow 2 sensor (run-log only, no MAC committed)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from bleak import BleakScanner

FLOW_SERVICE_BASE = "30390000-4E55-4C10-9DCE-B654F35FDF99"


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def main() -> None:
    print(f"[{iso_now()}] Scanning 8 seconds for Flow 2 ...")
    pairs = await BleakScanner.discover(timeout=8.0, return_adv=True)
    found = False
    for d, adv in pairs.values():
        uuids = adv.service_uuids or []
        name = d.name or ""
        match = FLOW_SERVICE_BASE.lower() in [u.lower() for u in uuids] or "FLOW" in name.upper()
        if match:
            found = True
            print(f"[{iso_now()}] FLOW device: name={name!r} address={d.address} uuids={uuids}")
        else:
            print(f"[{iso_now()}]   other: name={name!r} address={d.address} uuids={uuids}")
    print(f"[{iso_now()}] Scan complete. {len(pairs)} device(s) seen, flow_match={found}")


if __name__ == "__main__":
    asyncio.run(main())
