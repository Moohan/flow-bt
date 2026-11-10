#!/usr/bin/env python3
"""
Task 2: scan plume_app_full_20261109.btsnoop for every ATT write (WRITE_REQ 0x12,
WRITE_CMD 0x52) and every ATT notification/indication (HV_NOTIFICATION 0x1b,
HV_INDICATION 0x1d). Reports handle, value, real timestamp (from btsnoop header ts),
truncation. For writes to COMMAND handle 0x0025, shows what device->phone traffic
followed within 2 seconds.
Layout: pdata = [4-byte prefix][HCI packet]; HCI ACL at pd[4..]; datalen at pd[7:9].
Direction: dirbit 0 = host->controller (phone writes), 1 = controller->host.
No MACs or secrets.
"""
import struct
import sys
from pathlib import Path

ATT_OP = {
    0x12: "WRITE_REQ", 0x13: "WRITE_RSP", 0x52: "WRITE_CMD",
    0x1B: "HV_NOTIFICATION", 0x1D: "HV_INDICATION", 0x1E: "HV_CONFIRMATION",
}

data = Path(sys.argv[1] if len(sys.argv) > 1 else "research/captures/plume_app_full_20261109.btsnoop").read_bytes()
assert data[:8] == b"btsnoop\x00"
off = 12
recs = []
while off + 24 <= len(data):
    orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
    ts = struct.unpack(">Q", data[off + 16:off + 24])[0]  # absolute us (btsnoop header, not per-record)
    pdata = data[off + 24:off + 24 + incl]
    prefix4 = struct.unpack(">I", pdata[:4])[0] if len(pdata) >= 4 else 0  # per-record relative us
    recs.append(dict(n=len(recs), orig=orig, incl=incl, dirbit=flags & 1, ts=ts, prefix4=prefix4, pdata=pdata))
    off += 24 + incl

t0 = recs[0]["prefix4"] if recs else 0
def t_s(r): return (r["prefix4"] - t0) / 1e6

writes = []
notifs = []
for r in recs:
    pd = r["pdata"]
    if len(pd) < 9 or pd[4] != 0x02:
        continue
    handle_field = struct.unpack("<H", pd[5:7])[0]
    conn = handle_field & 0x0FFF
    pb = (handle_field >> 12) & 0x3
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
        writes.append(dict(n=r["n"], t=t_s(r), dir="TX" if r["dirbit"] == 0 else "RX",
                           op=ATT_OP[op], handle=h, val=att[3:].hex(" "),
                           trunc=truncated, conn=conn, pb=pb, plen=plen, incl=len(l2cap)))
    elif op in (0x1B, 0x1D) and len(att) >= 3:
        h = struct.unpack("<H", att[1:3])[0]
        notifs.append(dict(n=r["n"], t=t_s(r), dir="TX" if r["dirbit"] == 0 else "RX",
                           op=ATT_OP[op], handle=h, val=att[3:].hex(" "),
                           trunc=truncated, conn=conn))

print(f"records={len(recs)}  t0={t0}")
print(f"ATT writes: {len(writes)}   notifications/indications: {len(notifs)}")
print()
print("=== ALL WRITES TO COMMAND 0x0025 (chronological, real timestamps) ===")
cmd_writes = [w for w in writes if w["handle"] == 0x0025]
print(f"count: {len(cmd_writes)}")
print(f"{'rec':>6} {'t(s)':>10} {'dir':<3} {'op':<11} {'value':<34} {'trunc':<6} incl/plen")
for w in cmd_writes:
    print(f"#{w['n']:05d} {w['t']:10.3f} {w['dir']:<3} {w['op']:<11} {w['val']:<34} {str(w['trunc']):<6} {w['incl']}/{w['plen']}")

print()
print("=== For each COMMAND write: traffic within +2s ===")
for w in cmd_writes:
    lo, hi = w["t"], w["t"] + 2.0
    following = [r for r in notifs if lo < r["t"] <= hi]
    # also any write_rsp (op 0x13) - not captured in notifs; skip
    tags = []
    for r in following:
        tags.append(f"t+{r['t']-w['t']:+.3f}s {r['op']} 0x{r['handle']:04x} val={r['val']} trunc={r['trunc']}")
    print(f"\n--- CMD write #{w['n']:05d} t+{w['t']:.3f}s {w['op']} val={w['val']} trunc={w['trunc']} ---")
    if tags:
        for tg in tags:
            print(f"    {tg}")
    else:
        print("    (no notification/indication within +2s)")

