#!/usr/bin/env python3
"""
Task 2 evidence: enumerate every ATT operation in plume_app_sync_20261105.pcapng.
Direction: pkt[3] 0=phone->device (TX/write), 1=device->phone (RX).
L2CAP frame layout observed: [len_LE(2)][cid=0x0004(2)][ATT payload].
Prints: index, rel ms, direction, ATT op, handle, value, truncated flag.
Also prints HCI events / write responses. No MACs or secrets.
"""
import struct
from pathlib import Path

ATT_OP = {
    0x01: "ERROR_RSP", 0x02: "MTU_REQ", 0x03: "MTU_RSP",
    0x08: "READ_BY_TYPE_REQ", 0x09: "READ_BY_TYPE_RSP",
    0x0A: "READ_REQ", 0x0B: "READ_RSP",
    0x0C: "READ_BLOB_REQ", 0x0D: "READ_BLOB_RSP",
    0x0E: "READ_MULTI_REQ", 0x0F: "READ_MULTI_RSP",
    0x10: "READ_BY_GROUP_TYPE_REQ", 0x11: "READ_BY_GROUP_TYPE_RSP",
    0x12: "WRITE_REQ", 0x13: "WRITE_RSP",
    0x1B: "HV_NOTIFICATION", 0x1D: "HV_INDICATION", 0x1E: "HV_CONFIRMATION",
    0x52: "WRITE_CMD",
}
HCI_TYPE = {0x01: "CMD", 0x02: "ACL", 0x04: "EVT"}

data = Path("research/captures/plume_app_sync_20261105.pcapng").read_bytes()
off = 0
t0 = None
rows = []
while off + 12 <= len(data):
    btype, blen = struct.unpack("<II", data[off:off + 8])
    if btype != 6:
        off += blen
        continue
    # EPB body at off+8: iface(4) ts_high(4) ts_low(4) caplen(4) origlen(4) pkt(...)
    iface, tsh, tsl = struct.unpack("<III", data[off + 8:off + 20])
    caplen, origlen = struct.unpack("<II", data[off + 20:off + 28])
    pkt = data[off + 28:off + 28 + caplen]
    off += blen
    ts = (tsh << 32) | tsl
    if t0 is None:
        t0 = ts
    rel_ms = (ts - t0) / 1000.0
    if len(pkt) < 5:
        continue
    dirb = pkt[3]
    hci = pkt[4:]
    htype = hci[0]
    truncated = caplen < origlen
    if htype != 0x02 or len(hci) < 5:
        rows.append((rel_ms, dirb, HCI_TYPE.get(htype, f"0x{htype:02x}"), "", "", "", truncated, ""))
        continue
    handle_field = struct.unpack("<H", hci[1:3])[0]
    conn = handle_field & 0x0FFF
    pb = (handle_field >> 12) & 0x3
    datalen = struct.unpack("<H", hci[3:5])[0]
    payload = hci[5:5 + datalen]
    cap_trunc = len(payload) < datalen
    truncated = truncated or cap_trunc
    op = handle = val = ""
    if len(payload) >= 4 and struct.unpack("<H", payload[2:4])[0] == 0x0004:
        att = payload[4:]
        att_len = struct.unpack("<H", payload[0:2])[0]
        op_byte = att[0] if att else None
        op = ATT_OP.get(op_byte, f"0x{op_byte:02x}") if op_byte is not None else ""
        if len(att) >= 3:
            handle = f"0x{att[1]:02x}{att[2]:02x}"
            end = 3 + max(0, att_len - 3) if att_len else len(att)
            val = att[3:end].hex(" ")
    rows.append((rel_ms, dirb, "ACL", op, handle, val, truncated, f"conn={conn} PB={pb} datalen={datalen} caplen={caplen} origlen={origlen}"))

print(f"total ACL rows: {len(rows)}")
print(f"{'ms':>8} {'dir':<4} {'op':<18} {'handle':<8} {'value':<38} {'trunc':<6} extra")
print("-" * 130)
for rel_ms, dirb, _h, op, handle, val, truncated, extra in rows:
    arrow = "TX" if dirb == 0 else "RX"
    print(f"{rel_ms:8.0f} {arrow:<4} {op:<18} {handle:<8} {val:<38} {str(truncated):<6} {extra}")
