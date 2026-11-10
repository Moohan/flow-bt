#!/usr/bin/env python3
"""Debug: dump raw pdata/att for WRITE_REQ records whose handle decoded None."""
import struct
from pathlib import Path

data = Path("research/captures/plume_app_full_20261109.btsnoop").read_bytes()
off = 12
t0 = None
shown = 0
while off + 24 <= len(data) and shown < 12:
    orig, incl, flags, drops = struct.unpack_from(">IIII", data, off)
    pdata = data[off + 24: off + 24 + incl]
    ts = struct.unpack_from(">I", pdata, 0)[0] if len(pdata) >= 4 else 0
    if t0 is None:
        t0 = ts
    if len(pdata) >= 9 and pdata[4] == 0x02:
        hle = struct.unpack_from("<H", pdata, 5)[0]
        acl = hle & 0x0FFF
        if acl != 0x0042:
            off += 24 + incl
            continue
        plen = struct.unpack_from("<H", pdata, 7)[0]
        l2cap = pdata[9: 9 + plen]
        if len(l2cap) >= 4:
            cid = struct.unpack_from("<H", l2cap, 2)[0]
            att = l2cap[4:]
            if cid in (0x0004, 0x0005) and len(att) >= 1 and att[0] == 0x12:
                handle = struct.unpack_from("<H", att, 1)[0] if len(att) >= 3 else None
                if handle is None:
                    print(f"ts={ (ts-t0)/1e6:.3f} incl={incl} plen={plen} "
                          f"pdata={pdata.hex(' ')}")
                    print(f"   l2cap={l2cap.hex(' ')}")
                    print(f"   att={att.hex(' ')} len={len(att)}")
                    shown += 1
    off += 24 + incl
print("done")
