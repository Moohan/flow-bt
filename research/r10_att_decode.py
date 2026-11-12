#!/usr/bin/env python3
"""
Research helper: ATT-level decode of the R10 btsnoop capture
(research/captures/plume_app_full_20261109.btsnoop, gitignored).

Layout per capture-analysis-2.md:
  per record: [orig_len(4)][incl_len(4)][flags(4)][drops(4)][ts(8)] + pdata
  pdata = [4-byte relative-ts prefix (BE uint32 microseconds)]
          [HCI type byte: 0x01 CMD, 0x02 ACL, 0x04 EVT]
          [HCI payload]

The btsnoop hdr_ts field is constant (14.89 s) for every record, so relative
time = prefix_us - base_us where base_us is the prefix of record 0
(== the t= times in research/captures/conn_0042.txt).

Direction is inferred from ATT opcode semantics (the capture's direction bit
is not reliable per capture-analysis-2 §2):
  phone->device: ATT_WRITE_REQ 0x12, ATT_WRITE_CMD 0x14, ATT_READ_REQ 0x0a,
                 ATT_READ_BY_TYPE_REQ 0x08, ATT_READ_BY_GROUP_TYPE_REQ 0x0e,
                 ATT_MTU_REQ 0x02 (signaling CID 0x0005), HANDLE_VALUE_CNF 0x1e
  device->phone: ATT_NOTIFICATION 0x1b, ATT_INDICATION 0x1d, ATT_WRITE_RSP 0x13,
                 ATT_READ_RSP 0x0b, ATT_MTU_RSP 0x03 (signaling CID 0x0005)

Only parses and prints; writes nothing to committed folders.
Run: python research/r10_att_decode.py
"""
from __future__ import annotations

import struct
import sys

ATT_OP = {
    0x02: "MTU_REQ", 0x03: "MTU_RSP", 0x06: "FIND_INFO_REQ", 0x07: "ERROR_RSP",
    0x08: "READ_BY_TYPE_REQ", 0x09: "READ_BY_TYPE_RSP", 0x0A: "READ_REQ",
    0x0B: "READ_RSP", 0x0C: "READ_BLOB_REQ", 0x0D: "READ_BLOB_RSP",
    0x0E: "READ_BY_GROUP_TYPE_REQ", 0x0F: "READ_BY_GROUP_TYPE_RSP",
    0x12: "WRITE_REQ", 0x13: "WRITE_RSP", 0x1B: "NOTIFICATION", 0x1D: "INDICATION",
    0x1E: "HANDLE_VALUE_CNF",
}

CLIENT_OPS = {0x02, 0x06, 0x08, 0x0a, 0x0c, 0x0e, 0x12, 0x14, 0x1e}
SERVER_OPS = {0x03, 0x07, 0x09, 0x0b, 0x0d, 0x0f, 0x10, 0x13, 0x1b, 0x1d}


def parse_records(path: str):
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"btsnoop\x00":
        raise ValueError(f"not a btsnoop file: {data[:8]!r}")
    off = 12
    records = []
    while off + 24 <= len(data):
        orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
        ts_us = struct.unpack(">Q", data[off + 16:off + 24])[0]
        pdata = data[off + 24:off + 24 + incl]
        records.append(dict(off=off, incl=incl, flags=flags, drops=drops,
                            ts_us=ts_us, pdata=pdata))
        off += 24 + incl
    return data, records


def decode_acl(pd):
    """pd = HCI payload after the type byte. Returns dict or None."""
    if len(pd) < 4:
        return None
    handle_flags = struct.unpack("<H", pd[0:2])[0]
    handle = handle_flags & 0x0FFF
    pb = (handle_flags >> 12) & 0x3
    l2cap_len = struct.unpack("<H", pd[2:4])[0]
    payload = pd[4:4 + l2cap_len]
    return dict(handle=handle, pb=pb, l2cap_len=l2cap_len, payload=payload,
                truncated=len(payload) < l2cap_len)


def decode_l2cap(payload):
    """payload = [captured_len(2)][cid(2)][ATT payload(captured_len-2)].

    This capture's HCI ACL length field runs 4 bytes long (capture truncation
    quirk), so the self-describing captured_len field is authoritative.
    """
    if len(payload) < 4:
        return None
    captured_len = struct.unpack("<H", payload[0:2])[0]
    cid = struct.unpack("<H", payload[2:4])[0]
    att = payload[4:4 + captured_len - 2]
    return dict(cid=cid, captured_len=captured_len, att=att,
                truncated=len(att) < captured_len - 2)


def decode_att(att):
    if not att:
        return None
    opcode = att[0]
    return dict(opcode=opcode, name=ATT_OP.get(opcode, f"OP(0x{opcode:02x})"),
                body=att[1:])


def direction(opcode: int) -> str:
    if opcode in CLIENT_OPS:
        return "TX"
    if opcode in SERVER_OPS:
        return "RX"
    return "?"


def main() -> int:
    path = "research/captures/plume_app_full_20261109.btsnoop"
    data, records = parse_records(path)
    base_us = int.from_bytes(records[0]["pdata"][:4], "big")
    print(f"base prefix (record 0): {base_us} us = {base_us / 1e6:.3f}s\n")

    events = []
    for r in records:
        pd = r["pdata"]
        if len(pd) < 5:
            continue
        prefix_us = int.from_bytes(pd[0:4], "big")
        t_rel = (prefix_us - base_us) / 1e6
        htype = pd[4]
        if htype != 0x02:
            continue  # only ACL for the ATT timeline
        acl = decode_acl(pd[5:])
        if acl is None or acl["handle"] != 0x0042:
            continue
        l2 = decode_l2cap(acl["payload"])
        if l2 is None or l2["cid"] not in (0x0004, 0x0005):
            continue
        att = decode_att(l2["att"])
        events.append(dict(t=t_rel, r=r, acl=acl, l2=l2, att=att))

    print(f"{'t_rel(s)':>10} {'dir':>3} {'event':<32} {'detail'}")
    print("-" * 110)
    for e in events:
        t, att, l2, acl, r = e["t"], e["att"], e["l2"], e["acl"], e["r"]
        if att is None:
            continue
        op, name, body = att["opcode"], att["name"], att["body"]
        detail = ""
        if l2["cid"] == 0x0005 and op == 0x02 and len(body) >= 4:
            mtu = struct.unpack("<H", body[2:4])[0]
            detail = f"MTU_REQ client_mtu={mtu}"
        elif l2["cid"] == 0x0005 and op == 0x03 and len(body) >= 4:
            mtu = struct.unpack("<H", body[2:4])[0]
            detail = f"MTU_RSP server_mtu={mtu}"
        elif op == 0x12 and len(body) >= 3:
            handle = struct.unpack("<H", body[0:2])[0]
            val = body[3:]
            detail = f"WRITE_REQ handle=0x{handle:04x} value={val.hex(' ')}"
        elif op == 0x14 and len(body) >= 3:
            handle = struct.unpack("<H", body[0:2])[0]
            val = body[3:]
            detail = f"WRITE_CMD handle=0x{handle:04x} value={val.hex(' ')}"
        elif op == 0x1d and len(body) >= 3:
            handle = struct.unpack("<H", body[0:2])[0]
            val = body[3:]
            detail = f"INDICATION handle=0x{handle:04x} value={val.hex(' ')}"
        elif op == 0x1b and len(body) >= 3:
            handle = struct.unpack("<H", body[0:2])[0]
            val = body[3:]
            detail = f"NOTIFICATION handle=0x{handle:04x} value={val.hex(' ')}"
        elif op == 0x1e:
            detail = "HANDLE_VALUE_CNF (ATT confirmation)"
        elif op == 0x13:
            detail = "WRITE_RSP"
        else:
            detail = f"{name} body={body.hex(' ')}"
        trunc = " [TRUNCATED]" if (l2["truncated"] or acl["truncated"]) else ""
        print(f"{t:10.3f} {direction(op):>3} {name:<32} {detail}{trunc}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
