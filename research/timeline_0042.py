#!/usr/bin/env python3
"""Compact protocol timeline for connection 0x0042 (the Flow).

Prints: timestamp, direction, ATT opcode, handle, value for every
WRITE_REQ/WRITE_CMD (phone->device), NOTIFICATION/INDICATION/CONFIRMATION
(device->phone), plus MTU exchange and the connection events.
Values are shown fully; truncated writes flagged.
"""
import struct
import sys

ATT_OP = {
    0x01: "ERR", 0x02: "MTU_REQ", 0x03: "MTU_RSP", 0x08: "READ_BY_TYPE_REQ",
    0x09: "READ_BY_TYPE_RSP", 0x0a: "READ_REQ", 0x0b: "READ_RSP",
    0x10: "READ_BY_GROUP_TYPE_REQ", 0x11: "READ_BY_GROUP_TYPE_RSP",
    0x12: "WRITE_REQ", 0x13: "WRITE_RSP", 0x14: "WRITE_CMD",
    0x1b: "NOTIFY", 0x1d: "INDICATE", 0x1e: "CONFIRM",
}
ATT_CLIENT = {0x02, 0x04, 0x06, 0x08, 0x0a, 0x0c, 0x0e, 0x10, 0x12, 0x14, 0x1e, 0x1f}
ATT_SERVER = {0x01, 0x03, 0x05, 0x07, 0x09, 0x0b, 0x0d, 0x0f, 0x11, 0x13, 0x1b, 0x1d}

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
    if len(pdata) >= 5 and pdata[4] == 0x02 and len(pdata) >= 9:
        hle = struct.unpack("<H", pdata[5:7])[0]
        acl_handle = hle & 0x0FFF
        if acl_handle == 0x0042:
            plen = struct.unpack("<H", pdata[7:9])[0]
            l2cap = pdata[9:9 + plen]
            if len(l2cap) >= 4:
                cid = struct.unpack("<H", l2cap[2:4])[0]
                att = l2cap[4:]
                if cid in (0x0004, 0x0005) and len(att) >= 1:
                    op = att[0]
                    ah = struct.unpack("<H", att[1:3])[0] if len(att) >= 3 else None
                    val = att[3:] if len(att) >= 3 else b""
                    if op in (0x12, 0x14) or op in (0x1b, 0x1d, 0x1e, 0x13) or op in (0x02, 0x03):
                        direction = "TX" if op in ATT_CLIENT else "RX"
                        rows.append((ts, direction, op, ah, val, acl_handle, len(pdata), incl))
    off += 24 + incl
    n += 1

print(f"records scanned={n} t0={t0}")

out = open("research/captures/timeline_0042.txt", "w", encoding="utf-8")
ow = out.write
ow(f"{'ts_s':>9}  {'dir':3} {'op':10} {'handle':7} {'value':46} {'incl':6}\n")
ow("-" * 110 + "\n")
for ts, direction, op, ah, val, acl, plen_rec, incl in rows:
    t = (ts - t0) / 1e6
    name = ATT_OP.get(op, f"0x{op:02x}")
    htxt = f"0x{ah:04x}" if ah is not None else "?"
    ow(f"{t:9.3f}  {direction:3} {name:10} {htxt:7} {val.hex(' '):46} {incl:6}\n")
out.close()
print("wrote research/captures/timeline_0042.txt", len(rows), "rows")
