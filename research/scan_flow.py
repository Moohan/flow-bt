"""One-off BLE scan to look for a Flow 2 sensor in range.

Research-only script (lives in research/, never in src/). Prints discovered
devices; writes nothing to committed files (no MACs committed).
"""
from __future__ import annotations

import asyncio

from bleak import BleakScanner


async def main() -> None:
    print("Scanning 8 seconds ...")
    pairs = await BleakScanner.discover(timeout=8.0, return_adv=True)
    print(f"Found {len(pairs)} device(s):")
    for d, adv in pairs.values():
        rssi = adv.rssi if adv is not None else None
        print(f"  {d.address}  name={d.name!r}  rssi={rssi}")


if __name__ == "__main__":
    asyncio.run(main())
