#!/usr/bin/env python3
"""Dump ALL ACL records on connection 0x0042 within a time window, with direction/op/handle/value."""
import struct
import sys

ATT_OP = {
    0x01: "ERR", 0x02: "MTU_REQ", 0x03: "MTU_RSP", 0x04: "FIND_INFO_REQ",
    0x05: "FIND_INFO_RSP", 0x06: "FIND_BY_TYPE_REQ", 0x07: "FIND_BY_TYPE_RSP",
    0x08: "READ_BY_TYPE_REQ", 0x09: "READ_BY_TYPE_RSP", 0x0a: "READ_REQ",
    0x0b: "READ_RSP", 0x0c: "READ_BLOB_REQ", 0x0d: "READ_BLOB_RSP",
    0x0e: "READ_MULTI_REQ", 0x0f: "READ_MULTI_RSP", 0x10: "READ_BY_GROUP_TYPE_REQ",
    0x11: "READ_BY_GROUP_TYPE_RSP", 0x12: "WRITE_REQ", 0x13: "WRITE_RSP",
    0x14: "WRITE_CMD", 0x1b: "NOTIFY", 0x1d: "INDICATE", 0x1e: "CONFIRM",
    0x1f: "SIGNED_WRITE",
}
ATT_CLIENT = {0x02,0x04,0x06,0x08,0x0a,0x0c,0x0e,0x10,0x12,0x14,0x1e,0x1f}
ATT_SERVER = {0x01,0x03,0x05,0x07,0x09,0x0b,0x0d,0x0f,0x11,0x13,0x1b,0x1d}

t_lo = float(sys.argv[1]) if len(sys.argv) > 1 else 1632.0
t_hi = float(sys.argv[2]) if len(sys.argv) > 2 else 1636.0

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
        if acl_handle == 0x0042:
            plen = struct.unpack("<H", pdata[7:9])[0]
            l2cap = pdata[9:9 + plen]
            direction = "TX" if (flags & 1) == 0 else "RX"
            # refine direction for ACL via ATT opcode if possible
            if len(l2cap) >= 4:
                cid = struct.unpack("<H", l2cap[2:4])[0]
                att = l2cap[4:]
                if cid in (0x0004, 0x0005) and len(att) >= 1:
                    op = att[0]
                    if op in ATT_CLIENT:
                        direction = "TX"
                    elif op in ATT_SERVER:
                        direction = "RX"
                    ah = struct.unpack("<H", att[1:3])[0] if len(att) >= 3 else None
                    val = att[3:] if len(att) >= 3 else b""
                    rows.append((t, direction, acl_handle, cid, op, ah, val, pdata.hex(' ')))
    off += 24 + incl
    n += 1

print(f"window {t_lo}-{t_hi}s on 0x0042: {len(rows)} ACL records (t0={t0})")

out = open("research/captures/window_out.txt", "w", encoding="utf-8")
ow = out.write
ow(f"{'ts':9} {'dir':3} {'cid':6} {'op':10} {'handle':7} {'value'}\n")
for t, direction, acl, cid, op, ah, val, raw in rows:
    name = ATT_OP.get(op, f"0x{op:02x}")
    htxt = f"0x{ah:04x}" if ah is not None else "?"
    ow(f"{t:9.3f} {direction:3} 0x{cid:04x} {name:10} {htxt:7} {val.hex(' ')}\n")
out.close()
print("wrote research/captures/window_out.txt")
