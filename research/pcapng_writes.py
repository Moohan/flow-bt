#!/usr/bin/env python3
"""
Enumerate every HCI ACL packet in the Nov 5 pcapng, decode ACL + L2CAP + ATT,
and print a chronological inventory. Flags truncated packets (caplen < origlen).
Direction: byte0 of prefix 0 = host->controller (phone writes), 1 = controller->host.
No MACs or secrets printed.
"""
import struct
from pathlib import Path

ATT_OP = {
    0x01: "ERROR_RSP", 0x02: "MTU_REQ", 0x03: "MTU_RSP",
    0x04: "FIND_INFO_REQ", 0x05: "FIND_INFO_RSP",
    0x06: "READ_BY_TYPE_REQ", 0x07: "READ_BY_TYPE_RSP",  # (non-standard labels; real below)
    0x08: "READ_BY_TYPE_REQ", 0x09: "READ_BY_TYPE_RSP",
    0x0A: "READ_REQ", 0x0B: "READ_RSP",
    0x0C: "READ_BLOB_REQ", 0x0D: "READ_BLOB_RSP",
    0x0E: "READ_MULTI_REQ", 0x0F: "READ_MULTI_RSP",
    0x10: "READ_BY_GROUP_TYPE_REQ", 0x11: "READ_BY_GROUP_TYPE_RSP",
    0x12: "WRITE_REQ", 0x13: "WRITE_RSP",
    0x1B: "HV_NOTIFICATION", 0x1D: "HV_INDICATION", 0x1E: "HV_CONFIRMATION",
    0x52: "WRITE_CMD",
}

data = Path("research/captures/plume_app_sync_20261105.pcapng").read_bytes()
off = 0
t0 = None
rows = []
idx = 0
while off + 12 <= len(data):
    btype, blen = struct.unpack("<II", data[off:off + 8])
    if btype != 6:
        off += blen
        continue
    # EPB body starts at off+8: iface(4) ts_high(4) ts_low(4) caplen(4) origlen(4) pkt(...)
    iface, tsh, tsl = struct.unpack("<III", data[off + 8:off + 20])
    caplen, origlen = struct.unpack("<II", data[off + 20:off + 28])
    pkt = data[off + 28:off + 28 + caplen]
    ts = (tsh << 32) | tsl
    if t0 is None:
        t0 = ts
    rel_ms = (ts - t0) / 1000.0
    dirb = pkt[0] if pkt else None
    hci = pkt[4:] if len(pkt) >= 5 else b""
    truncated = caplen < origlen
    if len(hci) < 1:
        off += blen
        continue
    htype = hci[0]
    desc = ""
    att = None
    if htype == 0x02 and len(hci) >= 5:  # ACL Data
        handle_field = struct.unpack("<H", hci[1:3])[0]
        conn = handle_field & 0x0FFF
        pb = (handle_field >> 12) & 0x3
        bc = (handle_field >> 14) & 0x3
        datalen = struct.unpack("<H", hci[3:5])[0]
        payload = hci[5:5 + datalen]
        cap_trunc2 = len(payload) < datalen
        pb_tag = {0: "start", 1: "cont", 2: "complete", 3: "rsvd"}[pb]
        desc = (f"ACL conn=0x{conn:04x} PB={pb_tag} datalen={datalen} "
                f"caplen={caplen} origlen={origlen}")
        if truncated or cap_trunc2:
            desc += " TRUNCATED"
        # try L2CAP then ATT
        if len(payload) >= 4:
            cid = struct.unpack("<H", payload[0:2])[0]
            l2len = struct.unpack("<H", payload[2:4])[0]
            l2payload = payload[4:4 + l2len]
            if cid in (0x0004, 0x0005) and len(l2payload) >= 1:
                op = l2payload[0]
                att = (op, l2payload[1:], cid, l2len, len(l2payload))
        else:
            att = None
    elif htype == 0x04:
        desc = f"HCI Event len={len(hci)-1}"
    rows.append((idx, rel_ms, dirb, desc, att, truncated, pkt.hex(" ")))
    idx += 1
    off += blen

print(f"total ACL-ish rows: {len(rows)}")
print("=" * 110)
for idx, rel_ms, dirb, desc, att, truncated, raw in rows:
    arrow = "TX" if dirb == 0 else "RX"
    attstr = ""
    if att:
        op, val, cid, l2len, actual = att
        opname = ATT_OP.get(op, f"OP 0x{op:02x}")
        attstr = f" | ATT {opname} cid=0x{cid:04x} l2len={l2len} actual={actual} val={val.hex(' ')}"
    print(f"#{idx:04d} t+{rel_ms:9.0f}ms {arrow:3s} {desc}{attstr}")
    if truncated:
        print(f"     RAW: {raw}")
