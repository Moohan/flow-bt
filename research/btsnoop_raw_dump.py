#!/usr/bin/env python3
"""Dump raw pdata for records near a target t_rel (connection 0x0042)."""
import struct
from pathlib import Path

data = Path("research/captures/plume_app_full_20261109.btsnoop").read_bytes()
off = 12
t0 = None
targets = [1634.867, 1635.706, 1831.872, 1839.289]
while off + 24 <= len(data):
    orig, incl, flags, drops = struct.unpack_from(">IIII", data, off)
    pdata = data[off + 24: off + 24 + incl]
    ts = struct.unpack_from(">I", pdata, 0)[0] if len(pdata) >= 4 else 0
    if t0 is None:
        t0 = ts
    t = (ts - t0) / 1e6
    for tg in targets:
        if abs(t - tg) < 0.005 and len(pdata) >= 9 and pdata[4] == 0x02:
            hle = struct.unpack_from("<H", pdata, 5)[0]
            acl = hle & 0x0FFF
            plen = struct.unpack_from("<H", pdata, 7)[0]
            print(f"t={t:.3f} incl={incl} plen={plen} acl=0x{acl:04x}")
            print(f"  pdata={pdata.hex(' ')}")
    off += 24 + incl
print("done")
