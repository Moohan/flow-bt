#!/usr/bin/env python3
"""Scan ALL ATT PDUs for connection 0x0042 in the connection-setup window
(t_rel 1630.0-1635.5s) to find MTU exchange and CCCD subscription writes."""
import struct
from pathlib import Path

ATT_OP = {
    0x01: "ERR", 0x02: "MTU_REQ", 0x03: "MTU_RSP",
    0x08: "READ_BY_TYPE_REQ", 0x09: "READ_BY_TYPE_RSP",
    0x0A: "READ_REQ", 0x0B: "READ_RSP", 0x0C: "READ_BLOB_REQ", 0x0D: "READ_BLOB_RSP",
    0x0E: "READ_MULT_REQ", 0x0F: "READ_MULT_RSP",
    0x10: "READ_BY_GROUP_TYPE_REQ", 0x11: "READ_BY_GROUP_TYPE_RSP",
    0x12: "WRITE_REQ", 0x13: "WRITE_RSP", 0x14: "WRITE_CMD",
    0x1B: "NOTIFY", 0x1D: "INDICATE", 0x1E: "CONFIRM",
}

data = Path("research/captures/plume_app_full_20261109.btsnoop").read_bytes()
off = 12
t0 = None
rows = []
while off + 24 <= len(data):
    orig, incl, flags, drops = struct.unpack_from(">IIII", data, off)
    pdata = data[off + 24: off + 24 + incl]
    ts = struct.unpack_from(">I", pdata, 0)[0] if len(pdata) >= 4 else 0
    if t0 is None:
        t0 = ts
    t = (ts - t0) / 1e6
    if 1630.0 <= t <= 1635.6 and len(pdata) >= 9 and pdata[4] == 0x02:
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
            if cid in (0x0004, 0x0005) and len(att) >= 1:
                op = att[0]
                name = ATT_OP.get(op, f"0x{op:02x}")
                handle = struct.unpack_from("<H", att, 1)[0] if len(att) >= 3 else None
                val = att[3:] if len(att) >= 3 else b""
                truncated = len(l2cap) < plen
                rows.append((t, name, handle, val.hex(" "), truncated))
    off += 24 + incl

print(f"setup-window ATT rows: {len(rows)}")
for t, name, handle, val, tr in rows:
    h = f"0x{handle:04x}" if handle is not None else "?"
    print(f"{t:9.3f}  {name:14} {h:6} {val:44}  {'T' if tr else '.'}")
