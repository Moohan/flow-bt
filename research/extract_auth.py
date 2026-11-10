#!/usr/bin/env python3
"""Extract per-session AUTH writes (handle 0x002c) from the btsnoop capture.

This is a research helper that reads the gitignored btsnoop capture and reports
the exact bytes written to the AUTH value handle in each session. Results are
written ONLY to the gitignored research/captures/ directory — never to committed
files, and never including any MAC address.

NOTE: In this capture the AUTH write records are truncated by the btsnoop
recorder. The HCI data-length field indicates an 11-byte ATT payload (8-byte
auth value), but only 4 value bytes are present in the captured record. The
full 8-byte per-session auth value is therefore NOT recoverable from this
capture alone. The recovered partial bytes are reported below with truncation
flagged.

Run:  python research/extract_auth.py
"""
from __future__ import annotations

import struct
from pathlib import Path

CAPTURE = Path("research/captures/plume_app_full_20261109.btsnoop")
OUT = Path("research/captures/auth_extraction.log")
AUTH_HANDLE = 0x002C  # AUTH characteristic value handle (capture-specific)


def main() -> None:
    data = CAPTURE.read_bytes()
    if data[:8] != b"btsnoop\x00":
        raise ValueError(f"not a btsnoop file: magic={data[:8]!r}")

    off = 12
    record_no = 0
    results: list[dict] = []

    while off + 24 <= len(data):
        orig, incl, _flags, _drops = struct.unpack(">IIII", data[off:off + 16])
        pdata = data[off + 24:off + 24 + incl]

        if len(pdata) >= 9 and pdata[4] == 0x02:  # HCI ACL Data
            acl_handle = struct.unpack("<H", pdata[5:7])[0] & 0x0FFF
            plen = struct.unpack("<H", pdata[7:9])[0]  # HCI data-length field
            l2cap = pdata[9:9 + plen]
            if len(l2cap) >= 4:
                cid = struct.unpack("<H", l2cap[2:4])[0]
                att = l2cap[4:]
                if (
                    cid in (0x0004, 0x0005)
                    and len(att) >= 3
                    and att[0] == 0x12  # ATT_WRITE_REQ
                ):
                    handle = struct.unpack("<H", att[1:3])[0]
                    if handle == AUTH_HANDLE:
                        value_captured = att[3:]
                        # Expected ATT payload size = L2CAP length field - 4-byte L2CAP header
                        expected_att = max(plen - 4, 0)
                        expected_value = max(expected_att - 3, 0)  # -opcode(1) -handle(2)
                        results.append({
                            "record": record_no,
                            "offset": off,
                            "acl": acl_handle,
                            "hci_data_len": plen,
                            "l2cap_captured": len(l2cap),
                            "att_captured": len(att),
                            "value_captured": value_captured.hex(" "),
                            "value_captured_len": len(value_captured),
                            "expected_value_len": expected_value,
                            "truncated": len(value_captured) < expected_value,
                        })

        off += 24 + incl
        record_no += 1

    lines: list[str] = []
    lines.append("AUTH write extraction from plume_app_full_20261109.btsnoop")
    lines.append("================================================================")
    lines.append("")
    lines.append("Handle 0x002c = AUTH characteristic value handle (this capture only).")
    lines.append("No device MAC or phone BD address is stored here.")
    lines.append("")
    lines.append("IMPORTANT: btsnoop records are TRUNCATED. The HCI data-length field")
    lines.append("indicates an 11-byte ATT payload (opcode + 2-byte handle + 8-byte value),")
    lines.append("but only 4 value bytes are captured per record. The full 8-byte")
    lines.append("per-session auth value is NOT recoverable from this capture alone.")
    lines.append("")
    lines.append(f"Total AUTH writes to handle 0x{AUTH_HANDLE:04x}: {len(results)}")
    lines.append("")

    for r in results:
        lines.append(f"Record #{r['record']:05d} (offset 0x{r['offset']:06x}, ACL 0x{r['acl']:04x}):")
        lines.append(f"  HCI data-length field: {r['hci_data_len']} bytes")
        lines.append(f"  L2CAP payload captured: {r['l2cap_captured']} bytes")
        lines.append(f"  ATT PDU captured: {r['att_captured']} bytes")
        lines.append(
            f"  Auth value captured ({r['value_captured_len']} bytes): "
            f"{r['value_captured']}"
        )
        lines.append(f"  Expected auth value length: {r['expected_value_len']} bytes")
        lines.append(f"  Truncated: {r['truncated']} (missing "
                     f"{r['expected_value_len'] - r['value_captured_len']} bytes)")
        lines.append("")

    lines.append("Session mapping (per capture-analysis-2.md):")
    lines.append("  Session 1 AUTH write = record #01903 (t=1634.867s)")
    lines.append("  Session 2 AUTH write = record #02742 (t=1831.872s)")
    lines.append("")
    lines.append("Recovered partial auth bytes (4 of 8 bytes per session, truncated):")
    for r in results:
        lines.append(f"  Record #{r['record']:05d}: {r['value_captured']}")
    lines.append("")
    lines.append("These partial bytes are insufficient to replay authentication.")
    lines.append("The full 8-byte per-session auth value must be obtained another way.")
    lines.append("")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {OUT} ({len(results)} AUTH write(s) found)")


if __name__ == "__main__":
    main()
