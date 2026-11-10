#!/usr/bin/env python3
"""
Decode the btsnoop capture into a human-readable timeline.

Writes a clean UTF-8 report to research/captures/decode_report.txt.
Does NOT modify committed fixtures/docs.

Usage: python research/btsnoop_decode.py [capture.btsnoop]
"""
from __future__ import annotations

import struct
import sys
from datetime import datetime, timezone, timedelta

EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc)


def parse(path: str):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"btsnoop\x00", data[:8]
    version = struct.unpack(">I", data[8:12])[0]
    off = 12
    recs = []
    while off + 24 <= len(data):
        orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
        ts = struct.unpack(">Q", data[off + 16:off + 24])[0]
        pdata = data[off + 24:off + 24 + incl]
        recs.append({
            "idx": len(recs), "offset": off, "orig": orig, "incl": incl,
            "flags": flags, "dirbit": flags & 1, "drops": drops,
            "ts_us": ts, "ts": EPOCH + timedelta(microseconds=ts),
            "pdata": pdata,
        })
        off += 24 + incl
    return version, recs, data, off


ATT_OP = {
    0x02: "MTU_REQ", 0x03: "MTU_RSP", 0x04: "FIND_INFO_REQ", 0x05: "FIND_INFO_RSP",
    0x06: "FIND_BY_TYPE_REQ", 0x07: "FIND_BY_TYPE_RSP", 0x08: "READ_BY_TYPE_REQ",
    0x09: "READ_BY_TYPE_RSP", 0x0a: "READ_REQ", 0x0b: "READ_RSP", 0x0c: "READ_BLOB_REQ",
    0x0d: "READ_BLOB_RSP", 0x0e: "READ_MULTI_REQ", 0x0f: "READ_MULTI_RSP",
    0x10: "READ_BY_GROUP_TYPE_REQ", 0x11: "READ_BY_GROUP_TYPE_RSP", 0x12: "WRITE_REQ",
    0x13: "WRITE_RSP", 0x14: "WRITE_CMD", 0x1b: "HVX_NOTIFICATION", 0x1d: "HVX_INDICATION",
    0x1e: "HVX_CONFIRMATION", 0x1f: "SIGNED_WRITE_CMD", 0x52: "WRITE_CMD_EXT",
}
HCI_EVT = {
    0x0e: "CMD_COMPLETE", 0x0f: "CMD_STATUS", 0x3e: "LE_META",
}


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "research/captures/plume_app_full_20261109.btsnoop"
    version, recs, data, end = parse(path)
    out = open("research/captures/decode_report.txt", "w", encoding="utf-8")
    w = out.write
    w(f"btsnoop version={version} records={len(recs)} end={end} size={len(data)}\n")
    w(f"dirbit: 0=host->controller(TX), 1=controller->host(RX)  (assumed; verify)\n")
    w("=" * 110 + "\n")
    t0 = recs[0]["ts"] if recs else None
    for r in recs:
        pd = r["pdata"]
        rel = (r["ts"] - t0).total_seconds() if t0 else 0
        w(f"\n#{r['idx']:05d} off={r['offset']:6d} incl={r['incl']:4d} "
          f"flags={r['flags']:#06x} dirbit={r['dirbit']} drops={r['drops']} "
          f"t+{rel:9.3f}s ts={r['ts'].isoformat()}\n")
        w(f"    PDATA({len(pd)}): {pd.hex(' ')}\n")
        # Attempt interpretations
        if len(pd) >= 1:
            w(f"    pdata[0]=0x{pd[0]:02x} pdata[1]=0x{pd[1]:02x} (if len>=2)\n")
        # HCI ACL header guess: [handle 2 LE][len 2 LE]
        if len(pd) >= 4:
            h_le = struct.unpack("<H", pd[0:2])[0]
            h_hi = h_le & 0x0FFF
            pb = (h_le >> 12) & 3
            bc = (h_le >> 14) & 3
            l_le = struct.unpack("<H", pd[2:4])[0]
            w(f"    ACL-LE-guess: handle=0x{h_hi:04x}(raw0x{h_le:04x}) PB={pb} BC={bc} len={l_le}\n")
        # event guess if pdata[0] or pdata[1] is known evt
        for pos in (0, 1):
            if len(pd) > pos and pd[pos] in HCI_EVT:
                w(f"    EVENT-guess at pos{pos}: {HCI_EVT[pd[pos]]} (0x{pd[pos]:02x})\n")
    out.close()
    print("wrote research/captures/decode_report.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
