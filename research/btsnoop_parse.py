#!/usr/bin/env python3
"""
Research helper: parse a btsnoop / HCI snoop log into per-record fields.

Layout (BlueZ/Android btsnoop, version 1):
  file header: 8-byte magic "btsnoop\0" + uint32 BE version (=1)
  per record:
    uint32 BE original_length
    uint32 BE included_length
    uint32 BE packet_flags   (bit 0 = direction; see DIRECTION notes below)
    uint32 BE drops_count
    uint64 BE timestamp      (microseconds since 2000-01-01 00:00:00 UTC)
    uint8  packet_data[included_length]

HCI packet type byte (first byte of packet_data for HCI snoop):
  0x01 HCI Command        host -> controller
  0x02 HCI ACL Data       host <-> controller (direction bit decides)
  0x04 HCI Event          controller -> host
  0x0f HCI ISO Data

This script only PARSES and prints; it writes nothing to committed folders.
Run:  python research/btsnoop_parse.py research/captures/plume_app_full_20261109.btsnoop [limit]
"""
from __future__ import annotations

import struct
import sys
from datetime import datetime, timezone, timedelta

EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc)


def parse_btsnoop(path: str):
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"btsnoop\x00":
        raise ValueError(f"not a btsnoop file: magic={data[:8]!r}")
    version = struct.unpack(">I", data[8:12])[0]
    off = 12
    records = []
    while off + 24 <= len(data):
        orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
        ts = struct.unpack(">Q", data[off + 16:off + 24])[0]
        pdata = data[off + 24:off + 24 + incl]
        if len(pdata) < incl:
            print(f"WARNING: truncated record at offset {off}: want {incl} got {len(pdata)}", file=sys.stderr)
            pdata = pdata  # keep what we have
        records.append({
            "offset": off,
            "original_length": orig,
            "included_length": incl,
            "flags": flags,
            "direction_bit": flags & 1,
            "drops": drops,
            "timestamp_us": ts,
            "ts": EPOCH + timedelta(microseconds=ts),
            "packet_data": pdata,
        })
        off += 24 + incl
    return version, records, off


def hci_type_name(b: int) -> str:
    return {0x01: "CMD", 0x02: "ACL", 0x04: "EVT", 0x05: "SCO", 0x0F: "ISO"}.get(b, f"UNK(0x{b:02x})")


def acl_handle(pb: bytes) -> int | None:
    """HCI ACL packet: 2-byte handle flags (handle in low 12 bits, PB/BC in high 4)."""
    if len(pb) < 2:
        return None
    return struct.unpack("<H", pb[0:2])[0] & 0x0FFF


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "research/captures/plume_app_full_20261109.btsnoop"
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    version, records, end = parse_btsnoop(path)
    print(f"file={path} version={version} records={len(records)} end_offset={end} file_size={len(open(path,'rb').read())}")
    n = 0
    for r in records:
        pd = r["packet_data"]
        htype = hci_type_name(pd[0]) if pd else "EMPTY"
        handle = acl_handle(pd) if htype == "ACL" else None
        print(
            f"#{n:05d} off={r['offset']:6d} incl={r['included_length']:4d} "
            f"flags={r['flags']:#06x} dirbit={r['direction_bit']} drops={r['drops']} "
            f"ts={r['ts'].isoformat()} type={htype} acl_handle={handle} "
            f"data={pd[:16].hex(' ')}{' ...' if len(pd) > 16 else ''}"
        )
        n += 1
        if limit and n >= limit:
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())
