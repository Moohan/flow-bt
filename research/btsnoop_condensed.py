#!/usr/bin/env python3
"""Condensed Task 2 summary for btsnoop: each COMMAND 0x0025 write + whether DATA follows within 2s."""
import struct
from pathlib import Path

data = Path("research/captures/plume_app_full_20261109.btsnoop").read_bytes()
off = 12
recs = []
while off + 24 <= len(data):
    orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
    pdata = data[off + 24:off + 24 + incl]
    prefix4 = struct.unpack(">I", pdata[:4])[0] if len(pdata) >= 4 else 0
    recs.append(dict(n=len(recs), orig=orig, incl=incl, dirbit=flags & 1,
                     ts=struct.unpack(">Q", data[off + 16:off + 24])[0],
                     prefix4=prefix4, pdata=pdata))
    off += 24 + incl

t0 = recs[0]["prefix4"]
def t_s(r): return (r["prefix4"] - t0) / 1e6

writes = []; notifs = []
for r in recs:
    pd = r["pdata"]
    if len(pd) < 9 or pd[4] != 0x02:
        continue
    handle_field = struct.unpack("<H", pd[5:7])[0]
    plen = struct.unpack("<H", pd[7:9])[0]
    l2cap = pd[9:9 + plen]
    truncated = (r["incl"] < r["orig"]) or (len(l2cap) < plen)
    if len(l2cap) < 4:
        continue
    cid = struct.unpack("<H", l2cap[2:4])[0]
    att = l2cap[4:]
    if cid not in (0x0004, 0x0005) or len(att) < 1:
        continue
    op = att[0]
    if op in (0x12, 0x52) and len(att) >= 3:
        h = struct.unpack("<H", att[1:3])[0]
        writes.append(dict(n=r["n"], t=t_s(r), handle=h, val=att[3:].hex(" "), trunc=truncated))
    elif op in (0x1B, 0x1D) and len(att) >= 3:
        h = struct.unpack("<H", att[1:3])[0]
        notifs.append(dict(n=r["n"], t=t_s(r), op=op, handle=h, val=att[3:].hex(" "), trunc=truncated))

cmd = [w for w in writes if w["handle"] == 0x0025]
print(f"COMMAND 0x0025 writes: {len(cmd)} (all WRITE_REQ)")
print(f"{'rec':>6} {'t(s)':>9} {'value':<10} {'trunc':<6} | data-within-2s | first-follow")
for w in cmd:
    lo, hi = w["t"], w["t"] + 2.0
    fol = [r for r in notifs if lo < r["t"] <= hi]
    data_follows = any(r["op"] == 0x1B for r in fol)
    first = f"t+{fol[0]['t']-w['t']:+.3f}s { 'NOTIF' if fol[0]['op']==0x1B else 'IND' } 0x{fol[0]['handle']:04x} {fol[0]['val']}" if fol else "none"
    print(f"#{w['n']:05d} {w['t']:9.3f} {w['val']:<10} {str(w['trunc']):<6} | {str(data_follows):<12} | {first}")
