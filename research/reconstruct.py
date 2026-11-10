#!/usr/bin/env python3
"""
Reconstruct the two BLE sessions from plume_app_full_20261109.btsnoop.

Parses every record: relative timestamp (pdata[0:4] BE us), direction
(HCI type + ATT opcode semantics), ACL connection handle, L2CAP CID, ATT
opcode/handle/value, and HCI events (LE connection complete, MTU, etc.).

Writes research/captures/reconstruct_report.txt with a filtered, human-readable
timeline of the protocol-relevant events (connections, MTU, CCCD, AUTH,
commands, notifications/indications, writes) for both connections.
"""
from __future__ import annotations

import struct
import sys

ATT_OP = {
    0x01: "ATT_ERROR_RSP", 0x02: "ATT_MTU_REQ", 0x03: "ATT_MTU_RSP",
    0x04: "ATT_FIND_INFO_REQ", 0x05: "ATT_FIND_INFO_RSP",
    0x06: "ATT_FIND_BY_TYPE_REQ", 0x07: "ATT_FIND_BY_TYPE_RSP",
    0x08: "ATT_READ_BY_TYPE_REQ", 0x09: "ATT_READ_BY_TYPE_RSP",
    0x0a: "ATT_READ_REQ", 0x0b: "ATT_READ_RSP", 0x0c: "ATT_READ_BLOB_REQ",
    0x0d: "ATT_READ_BLOB_RSP", 0x0e: "ATT_READ_MULTI_REQ", 0x0f: "ATT_READ_MULTI_RSP",
    0x10: "ATT_READ_BY_GROUP_TYPE_REQ", 0x11: "ATT_READ_BY_GROUP_TYPE_RSP",
    0x12: "ATT_WRITE_REQ", 0x13: "ATT_WRITE_RSP", 0x14: "ATT_WRITE_CMD",
    0x1b: "ATT_NOTIFICATION", 0x1d: "ATT_INDICATION", 0x1e: "ATT_CONFIRMATION",
    0x1f: "ATT_SIGNED_WRITE_CMD",
}
ATT_CLIENT = {0x02, 0x04, 0x06, 0x08, 0x0a, 0x0c, 0x0e, 0x10, 0x12, 0x14, 0x1e, 0x1f}
ATT_SERVER = {0x01, 0x03, 0x05, 0x07, 0x09, 0x0b, 0x0d, 0x0f, 0x11, 0x13, 0x1b, 0x1d}
HCI_TYPE = {0x01: "CMD", 0x02: "ACL", 0x04: "EVT"}


def parse_records(path):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"btsnoop\x00"
    off = 12
    recs = []
    while off + 24 <= len(data):
        orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
        pdata = data[off + 24:off + 24 + incl]
        recs.append(dict(n=len(recs), off=off, incl=incl, flags=flags,
                         dirbit=flags & 1, pdata=pdata,
                         ts_us=struct.unpack(">I", pdata[:4])[0] if len(pdata) >= 4 else None))
        off += 24 + incl
    return recs


def classify(rec):
    """Return (direction, hci_type, handle, att) where direction in {TX,RX,?}."""
    pd = rec["pdata"]
    if len(pd) < 5:
        return ("?", "SHORT", None, None)
    t = pd[4]
    if t == 0x01:  # HCI Command -> phone->device
        return ("TX", "CMD", None, None)
    if t == 0x04:  # HCI Event -> device->phone
        return ("RX", "EVT", None, None)
    if t == 0x02:  # HCI ACL
        if len(pd) < 9:
            return ("?", "ACL", None, None)
        hle = struct.unpack("<H", pd[5:7])[0]
        handle = hle & 0x0FFF
        plen = struct.unpack("<H", pd[7:9])[0]
        l2cap = pd[9:9 + plen]
        if len(l2cap) < 4:
            return ("?", "ACL", handle, None)
        cid = struct.unpack("<H", l2cap[2:4])[0]
        att = l2cap[4:]
        if cid in (0x0004, 0x0005) and len(att) >= 1:
            op = att[0]
            ah = struct.unpack("<H", att[1:3])[0] if len(att) >= 3 else None
            val = att[3:] if len(att) >= 3 else b""
            direction = "TX" if op in ATT_CLIENT else ("RX" if op in ATT_SERVER else "?")
            return (direction, "ACL", handle, (op, ah, val, cid))
        return ("?", "ACL", handle, None)
    return ("?", f"UNK(0x{t:02x})", None, None)


def hci_event_detail(pd):
    """pd = full pdata (type at [4]). Return (kind, desc) for CMD/EVT."""
    t = pd[4]
    if t == 0x01 and len(pd) >= 8:
        opcode = struct.unpack("<H", pd[5:7])[0]
        plen = pd[7]
        return "CMD", f"opcode=0x{opcode:04x} plen={plen} payload={pd[8:8 + plen].hex(' ')}"
    if t == 0x04 and len(pd) >= 7:
        evt = pd[5]
        elen = pd[6]
        payload = pd[7:7 + elen]
        desc = f"evt=0x{evt:02x} len={elen} payload={payload.hex(' ')}"
        if evt == 0x3e and len(payload) >= 1:
            sub = payload[0]
            desc += f" LE_META subevt=0x{sub:02x}"
            if sub in (0x01, 0x0a) and len(payload) >= 13:
                # LE (Enhanced) Connection Complete: status(1) handle(2)
                # role(1) addr_type(1) peer_addr(6) ...
                status = payload[1]
                handle = struct.unpack("<H", payload[2:4])[0]
                role = payload[4]
                ptype = payload[5]
                addr = payload[6:12]
                desc += f" CONN status=0x{status:02x} handle=0x{handle:04x} role={role} addrtype={ptype} addr={addr.hex(':')}"
        return "EVT", desc
    return f"HCI(0x{t:02x})", pd.hex(" ")


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "research/captures/plume_app_full_20261109.btsnoop"
    recs = parse_records(path)
    t0 = recs[0]["ts_us"] if recs else 0
    out = open("research/captures/reconstruct_report.txt", "w", encoding="utf-8")
    w = out.write
    w(f"records={len(recs)}  first_ts_us={t0}  span_s={(recs[-1]['ts_us']-t0)/1e6:.2f}\n")
    w("Legend: TX=phone->device, RX=device->phone. ts = seconds from first record.\n")
    w("Direction: HCI CMD=TX, HCI EVT=RX, ACL from ATT opcode semantics.\n")
    w("=" * 130 + "\n")
    for r in recs:
        direction, htype, handle, att = classify(r)
        t = (r["ts_us"] - t0) / 1e6
        pd = r["pdata"]
        line = f"#{r['n']:05d} t={t:9.3f}s {direction:3s} {htype:5s}"
        if handle is not None:
            line += f" hdl=0x{handle:04x}"
        if att is not None:
            op, ah, val, cid = att
            name = ATT_OP.get(op, f"0x{op:02x}")
            htxt = f"0x{ah:04x}" if ah is not None else "?"
            line += f" cid=0x{cid:04x} {name} handle={htxt} val={val.hex(' ')}"
        else:
            if len(pd) >= 5:
                kind, detail = hci_event_detail(pd)
                line += f" {detail}"
            else:
                line += " EMPTY"
        w(line + "\n")
    out.close()
    print("wrote research/captures/reconstruct_report.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
