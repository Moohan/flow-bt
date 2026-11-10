#!/usr/bin/env python3
"""
Research helper: scan the btsnoop capture for ATT Read operations.

Finds every ATT Read Request (0x0a), Read Response (0x0b), Read Blob Request
(0x0c), Read Blob Response (0x0d), Read Multiple Request (0x0e) and Read
Multiple Response (0x0f) in
research/captures/plume_app_full_20261109.btsnoop, and reports:
  * every read targeting the AUTH value handle (0x002C in this capture), and
  * every read in the 60 s window before each AUTH write (records #01903 and
    #02742 per extract_auth.py / capture-analysis-2.md).

This capture's btsnoop layout (discovered by btsnoop_full.py):
  per record: 24-byte header (orig, incl, flags, drops, ts_us-BE) then
  pdata = 4-byte prefix (BE uint32 = relative microseconds) + HCI packet.
  Direction bit: 0 = host->controller (phone -> device), 1 = controller->host.

Writes ONLY to stdout (and optionally a file argument). Writes nothing to
committed folders. No MAC addresses are recorded.

Run:  python research/btsnoop_reads.py [capture.btsnoop] [out.txt]
"""
from __future__ import annotations

import struct
import sys
from datetime import datetime, timezone
from pathlib import Path

EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc)
DEFAULT_CAPTURE = Path("research/captures/plume_app_full_20261109.btsnoop")
AUTH_HANDLE = 0x002C  # AUTH value handle in this capture (capture-specific)
WINDOW_S = 60.0  # seconds before each AUTH write to scrutinize

ATT_OP = {
    0x08: "ATT_READ_BY_TYPE_REQ",
    0x09: "ATT_READ_BY_TYPE_RSP",
    0x0A: "ATT_READ_REQ",
    0x0B: "ATT_READ_RSP",
    0x0C: "ATT_READ_BLOB_REQ",
    0x0D: "ATT_READ_BLOB_RSP",
    0x0E: "ATT_READ_MULTI_REQ",
    0x0F: "ATT_READ_MULTI_RSP",
}

# AUTH write records from extract_auth.py (re-derived below for self-consistency)
AUTH_WRITE_RECORDS: list[int] = []


def parse_records(path: Path):
    data = path.read_bytes()
    assert data[:8] == b"btsnoop\x00", f"not a btsnoop file: magic={data[:8]!r}"
    version = struct.unpack(">I", data[8:12])[0]
    off = 12
    recs = []
    while off + 24 <= len(data):
        orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
        ts = struct.unpack(">Q", data[off + 16:off + 24])[0]
        pdata = data[off + 24:off + 24 + incl]
        recs.append(
            dict(
                n=len(recs),
                off=off,
                orig=orig,
                incl=incl,
                flags=flags,
                dirbit=flags & 1,
                drops=drops,
                ts=ts,
                pdata=pdata,
                prefix4=struct.unpack(">I", pdata[:4])[0] if len(pdata) >= 4 else None,
            )
        )
        off += 24 + incl
    return version, recs


def decode_hci(pd):
    """pd = pdata without the 4-byte prefix. Returns (kind, handle_or_none, payload)."""
    if len(pd) < 1:
        return "EMPTY", None, b""
    t = pd[0]
    if t == 0x02 and len(pd) >= 5:  # HCI ACL Data
        handle = struct.unpack("<H", pd[1:3])[0] & 0x0FFF
        plen = struct.unpack("<H", pd[3:5])[0]
        payload = pd[5:5 + plen]
        return "ACL", handle, payload
    if t == 0x04:  # HCI Event
        return "EVT", None, pd[1:]
    if t == 0x01:  # HCI Command
        return "CMD", None, pd[3:]
    return f"UNK_TYPE(0x{t:02x})", None, b""


def decode_att(op: int, rest: bytes) -> str:
    try:
        if op == 0x0A and len(rest) >= 2:  # READ_REQ: handle(2)
            return f"READ_REQ handle=0x{struct.unpack('<H', rest[:2])[0]:04x}"
        if op == 0x0B:
            return f"READ_RSP value={rest.hex(' ')} len={len(rest)}"
        if op == 0x0C and len(rest) >= 4:  # READ_BLOB_REQ: handle(2) + offset(2)
            handle = struct.unpack("<H", rest[:2])[0]
            offset = struct.unpack("<H", rest[2:4])[0]
            return f"READ_BLOB_REQ handle=0x{handle:04x} offset=0x{offset:04x}"
        if op == 0x0D:
            return f"READ_BLOB_RSP value={rest.hex(' ')} len={len(rest)}"
        if op == 0x0E:
            # READ_MULTI_REQ: list of 2-byte handles
            handles = [
                struct.unpack("<H", rest[i:i + 2])[0]
                for i in range(0, len(rest) - 1, 2)
            ]
            return "READ_MULTI_REQ handles=" + ",".join(f"0x{h:04x}" for h in handles)
        if op == 0x0F:
            return f"READ_MULTI_RSP value={rest.hex(' ')} len={len(rest)}"
        if op == 0x08 and len(rest) >= 4:  # READ_BY_TYPE_REQ: start(2) end(2) uuid
            start = struct.unpack("<H", rest[:2])[0]
            end = struct.unpack("<H", rest[2:4])[0]
            return (
                f"READ_BY_TYPE_REQ start=0x{start:04x} "
                f"end=0x{end:04x} uuid={rest[2:].hex(' ')}"
            )
        if op == 0x09:
            return f"READ_BY_TYPE_RSP data={rest.hex(' ')}"
        return f"{ATT_OP.get(op, f'ATT_UNK(0x{op:02x})')} data={rest.hex(' ')}"
    except Exception as exc:
        return f"{ATT_OP.get(op, op)} (decode error {exc}) data={rest.hex(' ')}"


def record_time_s(r, t0_prefix):
    if r["prefix4"] is None or t0_prefix is None:
        return None
    return (r["prefix4"] - t0_prefix) / 1e6


def main() -> int:
    cap = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CAPTURE
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    version, recs = parse_records(cap)
    t0_prefix = next((r["prefix4"] for r in recs if r["prefix4"] is not None), None)

    lines: list[str] = []
    w = lines.append

    w(f"ATT read scan of {cap}")
    w(f"btsnoop version={version} records={len(recs)}")
    w(f"AUTH value handle in this capture: 0x{AUTH_HANDLE:04x}")
    w(f"Read-analysis window: {WINDOW_S} s before each AUTH write")
    w("Direction: TX = phone->controller (host, read requests from app), "
      "RX = controller->phone (device, read responses)")
    w("=" * 110)

    # --- pass 1: locate AUTH writes (same method as extract_auth.py) ---
    auth_writes: list[dict] = []
    for r in recs:
        pd = r["pdata"]
        if len(pd) < 9 or pd[4] != 0x02:
            continue
        plen = struct.unpack("<H", pd[7:9])[0]
        l2cap = pd[9:9 + plen]
        if len(l2cap) < 4:
            continue
        cid = struct.unpack("<H", l2cap[2:4])[0]
        att = l2cap[4:]
        if cid in (0x0004, 0x0005) and len(att) >= 3 and att[0] == 0x12:
            handle = struct.unpack("<H", att[1:3])[0]
            if handle == AUTH_HANDLE:
                auth_writes.append(
                    dict(
                        record=r["n"],
                        t_s=record_time_s(r, t0_prefix),
                        value=att[3:].hex(" "),
                    )
                )

    w("")
    w(f"AUTH writes detected (to handle 0x{AUTH_HANDLE:04x}): {len(auth_writes)}")
    for aw in auth_writes:
        w(f"  record #{aw['record']:05d} t+{aw['t_s']:.3f}s  value={aw['value']}")
    AUTH_WRITE_RECORDS.extend(aw["record"] for aw in auth_writes)

    # --- pass 2: all ATT reads ---
    reads: list[dict] = []
    for r in recs:
        pd = r["pdata"]
        if len(pd) < 5 or pd[4] != 0x02:
            continue
        kind, _handle, _payload = decode_hci(pd[4:])
        if kind != "ACL":
            continue
        plen = struct.unpack("<H", pd[7:9])[0]
        l2cap = pd[9:9 + plen]
        if len(l2cap) < 4:
            continue
        cid = struct.unpack("<H", l2cap[2:4])[0]
        att = l2cap[4:]
        if cid not in (0x0004, 0x0005) or len(att) < 1:
            continue
        op = att[0]
        if op not in ATT_OP:
            continue
        reads.append(
            dict(
                record=r["n"],
                dirbit=r["dirbit"],
                t_s=record_time_s(r, t0_prefix),
                op=op,
                handle=_handle,
                desc=decode_att(op, att[1:]),
                raw=att.hex(" "),
            )
        )

    w("")
    w(f"Total ATT read PDUs in capture: {len(reads)}")
    reads_to_auth = [rd for rd in reads if _targets_handle(rd, AUTH_HANDLE)]
    w(f"Reads targeting AUTH handle 0x{AUTH_HANDLE:04x}: {len(reads_to_auth)}")
    if reads_to_auth:
        for rd in reads_to_auth:
            w(f"  record #{rd['record']:05d} dir={'RX' if rd['dirbit'] else 'TX'} "
              f"t+{rd['t_s']:.3f}s {rd['desc']}  raw={rd['raw']}")
    else:
        w("  NONE")

    # reads in the 60 s window before each AUTH write
    w("")
    for aw in auth_writes:
        if aw["t_s"] is None:
            continue
        lo = aw["t_s"] - WINDOW_S
        window = [
            rd
            for rd in reads
            if rd["t_s"] is not None and lo <= rd["t_s"] < aw["t_s"]
        ]
        w(f"--- Reads in [{lo:.0f}s, {aw['t_s']:.3f}s) before AUTH write "
          f"record #{aw['record']:05d} ---")
        if window:
            for rd in window:
                mark = "  <<< AUTH HANDLE" if _targets_handle(rd, AUTH_HANDLE) else ""
                w(f"  record #{rd['record']:05d} t+{rd['t_s']:.3f}s "
                  f"dir={'RX' if rd['dirbit'] else 'TX'} {rd['desc']}{mark}")
        else:
            w("  (no ATT reads in this window)")

    # --- all reads, full list (for the record) ---
    w("")
    w("=== All ATT reads in capture (chronological) ===")
    for rd in reads:
        mark = " <<< AUTH HANDLE" if _targets_handle(rd, AUTH_HANDLE) else ""
        w(f"  record #{rd['record']:05d} t+{rd['t_s']:.3f}s "
          f"dir={'RX' if rd['dirbit'] else 'TX'} {rd['desc']}{mark}")

    report = "\n".join(lines) + "\n"
    if out_path:
        out_path.write_text(report, encoding="utf-8")
        print(f"Wrote {out_path} ({len(reads)} read PDU(s))")
    else:
        print(report, end="")
    return 0


def _targets_handle(rd: dict, handle: int) -> bool:
    """True if a read PDU addresses the given attribute handle."""
    desc = rd["desc"]
    if desc.startswith("READ_REQ handle="):
        try:
            return int(desc.split("handle=0x")[1].split()[0], 16) == handle
        except (IndexError, ValueError):
            return False
    if desc.startswith("READ_BLOB_REQ handle="):
        try:
            return int(desc.split("handle=0x")[1].split()[0], 16) == handle
        except (IndexError, ValueError):
            return False
    if desc.startswith("READ_BY_TYPE_REQ start="):
        try:
            start = int(desc.split("start=0x")[1].split()[0], 16)
            end = int(desc.split("end=0x")[1].split()[0], 16)
            return start <= handle <= end
        except (IndexError, ValueError):
            return False
    if desc.startswith("READ_MULTI_REQ handles="):
        return any(int(h, 16) == handle for h in desc.split("handles=")[1].split(","))
    return False


if __name__ == "__main__":
    sys.exit(main())