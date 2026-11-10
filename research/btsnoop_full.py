#!/usr/bin/env python3
"""
Full btsnoop decoder for plume_app_full_20261109.btsnoop.

Discovered layout (this capture):
  btsnoop header: magic "btsnoop\0" + uint32 BE version(=1)
  per record:
    uint32 BE original_length   (full wire size; often > included_length -> truncated)
    uint32 BE included_length   (bytes captured)
    uint32 BE packet_flags      (bit0 = direction: 0=host->controller TX, 1=controller->host RX)
    uint32 BE drops_count
    uint64 BE timestamp         (reads constant 14.89s in this capture -> UNRELIABLE)
    uint8  pdata[included_length]
  pdata = [4-byte prefix (opaque; BE uint32 appears monotonic -> relative timestamp us)] [HCI packet]
  HCI packet starts at pdata[4] with type byte: 0x01 CMD, 0x02 ACL, 0x04 EVT.

ATT opcode map and L2CAP decoding are included.

Writes: research/captures/full_decode.txt  (one line per decoded ATT/HCI event)
"""
from __future__ import annotations

import struct
import sys

ATT_OP = {
    0x02: "ATT_MTU_REQ", 0x03: "ATT_MTU_RSP", 0x04: "ATT_FIND_INFO_REQ",
    0x05: "ATT_FIND_INFO_RSP", 0x06: "ATT_FIND_BY_TYPE_REQ", 0x07: "ATT_FIND_BY_TYPE_RSP",
    0x08: "ATT_READ_BY_TYPE_REQ", 0x09: "ATT_READ_BY_TYPE_RSP", 0x0a: "ATT_READ_REQ",
    0x0b: "ATT_READ_RSP", 0x0c: "ATT_READ_BLOB_REQ", 0x0d: "ATT_READ_BLOB_RSP",
    0x0e: "ATT_READ_MULTI_REQ", 0x0f: "ATT_READ_MULTI_RSP",
    0x10: "ATT_READ_BY_GROUP_TYPE_REQ", 0x11: "ATT_READ_BY_GROUP_TYPE_RSP",
    0x12: "ATT_WRITE_REQ", 0x13: "ATT_WRITE_RSP", 0x14: "ATT_WRITE_CMD",
    0x1b: "ATT_NOTIFICATION", 0x1d: "ATT_INDICATION", 0x1e: "ATT_CONFIRMATION",
    0x1f: "ATT_SIGNED_WRITE_CMD",
}

def parse_records(path: str):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"btsnoop\x00", data[:8]
    ver = struct.unpack(">I", data[8:12])[0]
    off = 12
    recs = []
    while off + 24 <= len(data):
        orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
        ts = struct.unpack(">Q", data[off + 16:off + 24])[0]
        pdata = data[off + 24:off + 24 + incl]
        recs.append(dict(n=len(recs), off=off, orig=orig, incl=incl, flags=flags,
                         dirbit=flags & 1, drops=drops, ts=ts,
                         pdata=pdata,
                         prefix4=struct.unpack(">I", pdata[:4])[0] if len(pdata) >= 4 else None))
        off += 24 + incl
    return ver, recs


def decode_hci(pd):
    """pd = pdata without the 4-byte prefix. Returns a description string."""
    if len(pd) < 1:
        return "EMPTY"
    t = pd[0]
    if t == 0x01:  # HCI Command
        if len(pd) < 4:
            return f"CMD(incomplete {pd.hex(' ')})"
        opcode = struct.unpack("<H", pd[1:3])[0]
        plen = pd[3]
        payload = pd[4:4 + plen]
        return f"CMD opcode=0x{opcode:04x} plen={plen} payload={payload.hex(' ')}"
    if t == 0x02:  # HCI ACL Data
        if len(pd) < 5:
            return f"ACL(incomplete {pd.hex(' ')})"
        hle = struct.unpack("<H", pd[1:3])[0]
        handle = hle & 0x0FFF
        pb = (hle >> 12) & 3
        bc = (hle >> 14) & 3
        plen = struct.unpack("<H", pd[3:5])[0]
        payload = pd[5:5 + plen]
        return (f"ACL handle=0x{handle:04x} pb={pb} bc={bc} len={plen} "
                f"payload={payload.hex(' ')} (captured {len(payload)}/{plen})")
    if t == 0x04:  # HCI Event
        if len(pd) < 2:
            return f"EVT(incomplete {pd.hex(' ')})"
        evt = pd[1]
        if len(pd) < 3:
            return f"EVT code=0x{evt:02x} incomplete"
        elen = pd[2]
        payload = pd[3:3 + elen]
        desc = f"EVT code=0x{evt:02x} len={elen} payload={payload.hex(' ')}"
        if evt == 0x3e and len(payload) >= 1:
            desc += f" LE_META subevt=0x{payload[0]:02x}"
        return desc
    return f"UNK_TYPE(0x{t:02x}) {pd.hex(' ')}"


def decode_att_payload(payload, direction):
    """Attempt to decode an ATT PDU from an L2CAP payload."""
    if not payload:
        return "ATT(empty)"
    op = payload[0]
    name = ATT_OP.get(op, f"ATT_UNK(0x{op:02x})")
    rest = payload[1:]
    try:
        if op == 0x12 and len(rest) >= 4:  # WRITE_REQ: handle(2) + value
            handle = struct.unpack("<H", rest[:2])[0]
            val = rest[2:]
            return f"{name} handle=0x{handle:04x} value={val.hex(' ')}"
        if op == 0x13 and len(rest) >= 2:  # WRITE_RSP
            return f"{name} handle=0x{struct.unpack('<H', rest[:2])[0]:04x}"
        if op == 0x1b and len(rest) >= 2:  # NOTIFICATION: handle(2) + value
            handle = struct.unpack("<H", rest[:2])[0]
            val = rest[2:]
            return f"{name} handle=0x{handle:04x} value={val.hex(' ')} len={len(val)}"
        if op == 0x1d and len(rest) >= 2:  # INDICATION
            handle = struct.unpack("<H", rest[:2])[0]
            val = rest[2:]
            return f"{name} handle=0x{handle:04x} value={val.hex(' ')} len={len(val)}"
        if op == 0x1e and len(rest) >= 2:  # CONFIRMATION
            return f"{name} handle=0x{struct.unpack('<H', rest[:2])[0]:04x}"
        if op == 0x0b and len(rest) >= 2:  # READ_RSP
            return f"{name} value={rest.hex(' ')}"
        if op in (0x09, 0x11):  # READ_BY_TYPE_RSP / READ_BY_GROUP_TYPE_RSP
            return f"{name} data={rest.hex(' ')}"
        if op == 0x03:  # MTU_RSP
            return f"{name} mtu=0x{struct.unpack('<H', rest[:2])[0]:04x}" if len(rest) >= 2 else name
        return f"{name} data={rest.hex(' ')}"
    except Exception as e:
        return f"{name} (decode error {e}) data={rest.hex(' ')}"


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "research/captures/plume_app_full_20261109.btsnoop"
    ver, recs = parse_records(path)
    out = open("research/captures/full_decode.txt", "w", encoding="utf-8")
    w = out.write
    w(f"btsnoop version={ver} records={len(recs)}\n")
    w(f"Legend: dir TX=host->controller(phone->device), RX=controller->host(device->phone)\n")
    w(f"Timestamp: pdata[0:4] BE uint32 = relative microseconds (header ts field is constant/unreliable)\n")
    w("=" * 130 + "\n")
    for r in recs:
        pd = r["pdata"]
        hci = pd[4:] if len(pd) >= 4 else pd
        t = hci[0] if hci else None
        tname = {0x01: "CMD", 0x02: "ACL", 0x04: "EVT"}.get(t, f"UNK(0x{t:02x})" if t is not None else "EMPTY")
        hci_desc = decode_hci(hci)
        att_desc = ""
        if t == 0x02 and len(hci) >= 5:
            plen = struct.unpack("<H", hci[3:5])[0]
            l2cap = hci[5:5 + plen]
            if len(l2cap) >= 4:
                cid = struct.unpack("<H", l2cap[2:4])[0]
                att_payload = l2cap[4:]
                if cid in (0x0004, 0x0005) and att_payload:
                    att_desc = " | " + decode_att_payload(att_payload, "RX" if r["dirbit"] else "TX")
        w(f"\n#{r['n']:05d} off={r['off']:6d} incl={r['incl']:4d} orig={r['orig']:6d} "
          f"dirbit={r['dirbit']} drops={r['drops']} prefix4=0x{r['prefix4']:08x} "
          f"hdr_ts={r['ts']}\n")
        w(f"    {tname} {hci_desc}{att_desc}\n")
    out.close()
    print("wrote research/captures/full_decode.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
