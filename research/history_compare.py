#!/usr/bin/env python3
"""Extract history notifications (ATT NOTIFY on handle 0x0028) per session on 0x0042.
Session boundary: connect events at 1631.634 (S1) and 1829.142 (S2); disconnects 1709.550 & 1924.163."""
import struct

data = open("research/captures/plume_app_full_20261109.btsnoop", "rb").read()
off = 12
n = 0
t0 = None
s1 = []  # (t, payload_hex)
s2 = []
while off + 24 <= len(data):
    orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
    pdata = data[off + 24:off + 24 + incl]
    ts = struct.unpack(">I", pdata[:4])[0] if len(pdata) >= 4 else 0
    if t0 is None:
        t0 = ts
    t = (ts - t0) / 1e6
    if len(pdata) >= 5 and pdata[4] == 0x02:
        hle = struct.unpack("<H", pdata[5:7])[0]
        acl = hle & 0x0FFF
        if acl == 0x0042 and len(pdata) >= 9:
            plen = struct.unpack("<H", pdata[7:9])[0]
            l2cap = pdata[9:9 + plen]
            if len(l2cap) >= 4:
                cid = struct.unpack("<H", l2cap[2:4])[0]
                att = l2cap[4:]
                if cid in (0x0004, 0x0005) and len(att) >= 3 and att[0] == 0x1b:
                    ah = struct.unpack("<H", att[1:3])[0]
                    val = att[3:]
                    if ah == 0x0028:
                        (s1 if t < 1710 else s2).append((t, val.hex(' ')))
    off += 24 + incl
    n += 1

out = open("research/captures/history_compare.txt", "w", encoding="utf-8")
ow = out.write
def emit(name, lst):
    ow(f"=== {name}: {len(lst)} notifications ===\n")
    tot = sum(len(v) for _, v in lst)
    ow(f"total notification payload bytes: {tot}\n")
    if lst:
        ow(f"first t={lst[0][0]:.3f} head={lst[0][1][:24]}\n")
        ow(f"last  t={lst[-1][0]:.3f} head={lst[-1][1][:24]}\n")
        # collect all 4-byte candidate timestamps (bytes after a leading 0x03/0x02/0x0d/0x07/0x0a count byte)
        stamps = set()
        for _, v in lst:
            b = bytes.fromhex(v)
            if len(b) >= 5 and b[0] in (0x02, 0x03, 0x07, 0x0a, 0x0d):
                stamps.add(b[1:5].hex(' '))
        ow(f"distinct leading timestamps (byte1-4): {len(stamps)}\n")
        for s in sorted(stamps):
            ow(f"   {s}\n")
    ow("\n")
emit("SESSION 1 (t<1710)", s1)
emit("SESSION 2 (t>1829)", s2)
out.close()
print("wrote research/captures/history_compare.txt", len(s1), len(s2))
