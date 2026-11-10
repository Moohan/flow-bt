#!/usr/bin/env python3
"""Scan all HCI events on the capture: connection completes, disconnections, MTU."""
import struct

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
    if len(pdata) >= 5 and pdata[4] == 0x04:  # HCI Event
        if len(pdata) >= 7:
            evt = pdata[5]; elen = pdata[6]
            payload = pdata[7:7 + elen]
            sub = payload[0] if len(payload) >= 1 else None
            rows.append((t, evt, sub, payload.hex(' '), flags & 1))
    off += 24 + incl
    n += 1

out = open("research/captures/events_out.txt", "w", encoding="utf-8")
ow = out.write
ow(f"t0={t0} total events={len(rows)}\n")
ow(f"{'ts':9} {'evt':6} {'sub':5} {'dir':4} payload\n")
for t, evt, sub, payload, d in rows:
    dname = "TX" if d == 0 else "RX"
    ow(f"{t:9.3f} 0x{evt:02x}   {sub if sub is not None else '-':<5} {dname:4} {payload}\n")
out.close()
print("wrote research/captures/events_out.txt", len(rows), "events")
