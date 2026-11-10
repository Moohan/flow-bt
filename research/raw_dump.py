#!/usr/bin/env python3
"""Raw pdata dump for all ACL records on a given connection within a time window.
Writes UTF-8 directly (avoids PowerShell UTF-16 redirection)."""
import struct
import sys

conn = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x0042
t_lo = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
t_hi = float(sys.argv[3]) if len(sys.argv) > 3 else 1e9

data = open("research/captures/plume_app_full_20261109.btsnoop", "rb").read()
off = 12
n = 0
t0 = None
rows = []
while off + 24 <= len(data):
    orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
    pdata = data[off + 24:off + 24 + incl]
    ts = struct.unpack(">I", pdata[:4])[0] if len(pdata) >= 4 else 0
    if t0 is None:
        t0 = ts
    t = (ts - t0) / 1e6
    if t_lo <= t <= t_hi and len(pdata) >= 5 and pdata[4] == 0x02:
        hle = struct.unpack("<H", pdata[5:7])[0]
        acl_handle = hle & 0x0FFF
        if acl_handle == conn:
            plen = struct.unpack("<H", pdata[7:9])[0]
            l2cap = pdata[9:9 + plen]
            direction = "TX" if (flags & 1) == 0 else "RX"
            rows.append((t, direction, acl_handle, plen, incl, pdata.hex(' '), l2cap.hex(' ') if len(l2cap) else ""))
    off += 24 + incl
    n += 1

out = open("research/captures/raw_out.txt", "w", encoding="utf-8")
ow = out.write
ow(f"conn=0x{conn:04x} window {t_lo}-{t_hi}s: {len(rows)} ACL records (t0={t0})\n")
ow(f"{'ts':9} {'dir':3} {'plen':5} {'incl':5} pdata\n")
ow(f"{'l2cap'}\n")
for t, direction, acl, plen, incl, pd, l2c in rows:
    ow(f"{t:9.3f} {direction:3} {plen:5d} {incl:5d} {pd}\n")
    if l2c:
        ow(f"       L2CAP: {l2c}\n")
out.close()
print("wrote research/captures/raw_out.txt", len(rows), "rows")
