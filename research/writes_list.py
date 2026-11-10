#!/usr/bin/env python3
"""List every ATT write (WRITE_REQ 0x12 / WRITE_CMD 0x14) in the capture,
grouped by connection handle, with unique values, to check for delete/ack commands."""
import struct
from collections import defaultdict

data = open("research/captures/plume_app_full_20261109.btsnoop", "rb").read()
off = 12
t0 = None
writes = defaultdict(list)  # acl_handle -> list of (t, value_hex)
while off + 24 <= len(data):
    orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
    pdata = data[off + 24:off + 24 + incl]
    ts = struct.unpack(">I", pdata[:4])[0] if len(pdata) >= 4 else 0
    if t0 is None:
        t0 = ts
    t = (ts - t0) / 1e6
    if len(pdata) >= 5 and pdata[4] == 0x02 and len(pdata) >= 9:
        hle = struct.unpack("<H", pdata[5:7])[0]
        acl = hle & 0x0FFF
        plen = struct.unpack("<H", pdata[7:9])[0]
        l2cap = pdata[9:9 + plen]
        if len(l2cap) >= 4:
            cid = struct.unpack("<H", l2cap[2:4])[0]
            att = l2cap[4:]
            if cid in (0x0004, 0x0005) and len(att) >= 3 and att[0] in (0x12, 0x14):
                ah = struct.unpack("<H", att[1:3])[0]
                val = att[3:]
                if len(val) >= 1:  # ignore zero-length/truncated
                    writes[acl].append((t, ah, val.hex(' ')))
    off += 24 + incl
    n = off  # placeholder

out = open("research/captures/writes_out.txt", "w", encoding="utf-8")
ow = out.write
for acl in sorted(writes):
    ow(f"=== Connection 0x{acl:04x}: {len(writes[acl])} writes ===\n")
    uniq = defaultdict(int)
    for t, ah, val in writes[acl]:
        uniq[(ah, val)] += 1
    for (ah, val), cnt in sorted(uniq.items()):
        ow(f"  handle=0x{ah:04x} count={cnt} value={val}\n")
    ow("\n")
out.close()
print("wrote research/captures/writes_out.txt")
for acl in sorted(writes):
    uniq = defaultdict(int)
    for t, ah, val in writes[acl]:
        uniq[(ah, val)] += 1
    print(f"0x{acl:04x}:")
    for (ah, val), cnt in sorted(uniq.items()):
        print(f"   h=0x{ah:04x} x{cnt} {val}")
