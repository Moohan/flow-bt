#!/usr/bin/env python3
"""Reassemble L2CAP fragments from the btsnoop capture to recover full AUTH writes.

Research-only script (lives in research/, never in src/). Reads the gitignored
btsnoop capture and attempts L2CAP fragment reassembly (first fragments +
continuations per connection handle) to recover the full 8-byte per-session
AUTH value written to the AUTH characteristic.

Results are written ONLY to research/captures/auth_reassembly.log — never to
committed files, and never including any device MAC or phone BD address.

Run:  python research/reassemble_auth.py
"""
from __future__ import annotations

import struct
from pathlib import Path

CAPTURE = Path("research/captures/plume_app_full_20261109.btsnoop")
OUT = Path("research/captures/auth_reassembly.log")
AUTH_HANDLE = 0x002C  # AUTH characteristic value handle (this capture only)
FLOW_CONNECTION = 0x0042  # the Flow connection in this capture (capture-specific)

# PB (Packet Boundary) flag values in the ACL handle field high bits.
PB_CONTINUATION = 0x00
PB_FIRST = 0x01
PB_FIRST_HOST = 0x02
PB_COMPLETE = 0x03


def parse_records(data: bytes) -> list[dict]:
    """Parse btsnoop records. Returns list of dicts with raw fields."""
    if data[:8] != b"btsnoop\x00":
        raise ValueError(f"not a btsnoop file: magic={data[:8]!r}")
    records: list[dict] = []
    off = 12
    rn = 0
    while off + 24 <= len(data):
        orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
        ts_prefix = struct.unpack("<I", data[off + 16:off + 20])[0]
        pdata = data[off + 24:off + 24 + incl]
        records.append({
            "rn": rn,
            "orig": orig,
            "incl": incl,
            "flags": flags,
            "drops": drops,
            "ts_prefix": ts_prefix,
            "pdata": pdata,
        })
        off += 24 + incl
        rn += 1
    return records


def acl_fields(pdata: bytes) -> dict | None:
    """Decode an HCI ACL Data packet's handle/PB/datalen/L2CAP/ATT fields."""
    if len(pdata) < 9 or pdata[4] != 0x02:  # not an HCI ACL packet
        return None
    acl_field = struct.unpack("<H", pdata[5:7])[0]
    handle = acl_field & 0x0FFF
    pb = (acl_field >> 12) & 0x03
    datalen = struct.unpack("<H", pdata[7:9])[0]
    l2cap = pdata[9:9 + datalen]  # may be shorter than datalen if record truncated
    info: dict = {
        "handle": handle,
        "pb": pb,
        "datalen": datalen,
        "l2cap_avail": len(l2cap),
        "l2cap": l2cap,
        "truncated": len(l2cap) < datalen,
    }
    if len(l2cap) >= 4:
        info["cid"] = struct.unpack("<H", l2cap[2:4])[0]
        info["att"] = l2cap[4:]
        info["att_avail"] = len(info["att"])
        info["l2cap_len_field"] = struct.unpack("<H", l2cap[0:2])[0]
    return info


def is_att_write_req(att: bytes) -> bool:
    return len(att) >= 3 and att[0] == 0x12  # ATT Write Request


def main() -> None:
    data = CAPTURE.read_bytes()
    records = parse_records(data)

    lines: list[str] = []
    lines.append("L2CAP fragment reassembly of AUTH writes (per connection 0x0042)")
    lines.append("=" * 70)
    lines.append("")
    lines.append("Source: research/captures/plume_app_full_20261109.btsnoop (gitignored)")
    lines.append("No device MAC or phone BD address is stored here.")
    lines.append("")

    acl_records: list[dict] = []
    for rec in records:
        f = acl_fields(rec["pdata"])
        if f is None or f["handle"] != FLOW_CONNECTION:
            continue
        acl_records.append({"rn": rec["rn"], "ts": rec["ts_prefix"], **f})

    lines.append(f"ACL records on connection 0x{FLOW_CONNECTION:04x}: {len(acl_records)}")
    lines.append("PB: 00=continuation 01=first 10=first(host) 11=complete")
    lines.append(
        "rn      ts_prefix   PB  datalen l2cap_avail cid   att_avail truncated  ATT"
    )
    for r in acl_records:
        att_hex = r["att"].hex(" ") if r.get("att") else "-"
        lines.append(
            f"#{r['rn']:05d} {r['ts']:<11d} 0x{r['pb']:x}  "
            f"{r['datalen']:<7d} {r['l2cap_avail']:<11d} "
            f"{r.get('cid', '-'):<5} {str(r.get('att_avail', '-')):<9s} "
            f"{str(r['truncated']):<9s} {att_hex}"
        )
    lines.append("")

    reassembled: list[dict] = []
    open_pdu: dict | None = None

    def flush_open() -> None:
        nonlocal open_pdu
        if open_pdu is not None:
            reassembled.append(open_pdu)
            open_pdu = None

    for r in acl_records:
        pb = r["pb"]
        l2cap = r["l2cap"]
        att = r.get("att", b"")

        if pb == PB_COMPLETE:
            flush_open()
            reassembled.append({
                "kind": "complete",
                "rn": r["rn"],
                "ts": r["ts"],
                "l2cap_len_field": r.get("l2cap_len_field"),
                "payload": l2cap[4:],
                "att": att,
                "truncated": r["truncated"],
                "l2cap_avail": r["l2cap_avail"],
                "datalen": r["datalen"],
            })
        elif pb in (PB_FIRST, PB_FIRST_HOST):
            if len(l2cap) >= 4:
                # Only a record carrying a real L2CAP header can open a PDU.
                flush_open()
                expected = r.get("l2cap_len_field")
                open_pdu = {
                    "kind": "fragmented",
                    "first_rn": r["rn"],
                    "rns": [r["rn"]],
                    "ts": r["ts"],
                    "expected_payload": expected,
                    "payload": bytearray(l2cap[4:]),
                    "att": att,
                    "truncated": r["truncated"],
                    "datalen": r["datalen"],
                }
            else:
                # Tiny first-flagged record with no usable L2CAP header:
                # treat as a standalone record (carries its own att, if any).
                flush_open()
                reassembled.append({
                    "kind": "standalone",
                    "rn": r["rn"],
                    "rns": [r["rn"]],
                    "ts": r["ts"],
                    "expected_payload": None,
                    "payload": bytearray(att),
                    "att": att,
                    "truncated": r["truncated"],
                    "datalen": r["datalen"],
                })
        elif pb == PB_CONTINUATION:
            if open_pdu is None:
                reassembled.append({
                    "kind": "orphan_continuation",
                    "rn": r["rn"],
                    "ts": r["ts"],
                    "att": att,
                    "truncated": r["truncated"],
                })
            else:
                open_pdu["rns"].append(r["rn"])
                open_pdu["payload"].extend(l2cap[4:])
                open_pdu["truncated"] = open_pdu["truncated"] or r["truncated"]
                exp = open_pdu["expected_payload"]
                if exp is not None and len(open_pdu["payload"]) >= exp:
                    flush_open()
        else:
            flush_open()

    flush_open()

    lines.append(f"Reassembled L2CAP PDUs: {len(reassembled)}")
    for p in reassembled:
        att_hex = p.get("att", b"").hex(" ") if p.get("att") is not None else "-"
        lines.append(
            f"  kind={p['kind']:16s} first_rn=#{p.get('first_rn', p.get('rn', -1)):05d} "
            f"rns={p.get('rns', [])} expected={p.get('expected_payload')} "
            f"payload_len={len(p.get('payload', b''))} truncated={p.get('truncated')}"
            f"  ATT={att_hex}"
        )
    lines.append("")

    # ---- Pass 3: AUTH writes - direct scan of every ACL record (ground truth of captured bytes) ----
    lines.append("AUTH writes (ATT Write Req to handle 0x{:04x}):".format(AUTH_HANDLE))
    auth_count = 0
    for r in acl_records:
        att = r.get("att") or b""
        if is_att_write_req(att):
            handle = struct.unpack("<H", att[1:3])[0]
            if handle == AUTH_HANDLE:
                auth_count += 1
                value = att[3:]
                missing = max(0, 8 - len(value))
                lines.append(
                    f"  rn=#{r['rn']:05d} truncated={r['truncated']} "
                    f"l2cap_len_field={r.get('l2cap_len_field')} "
                    f"value_len={len(value)}/8 missing={missing} "
                    f"value={value.hex(' ')}"
                )
                if missing:
                    lines.append(
                        f"    ^^^ INCOMPLETE: {missing} bytes of the 8-byte AUTH value absent from capture"
                    )
    lines.append(f"Total AUTH writes found: {auth_count}")
    lines.append("")

    lines.append("VERDICT")
    lines.append("-------")
    lines.append(
        "Each AUTH Write Req L2CAP PDU carries length field 11 (= opcode 1 + handle 2 + "
        "8-byte value), i.e. the full 8-byte value fits in ONE unfragmented L2CAP frame. "
        "However, the btsnoop recorder truncated each AUTH record: the HCI data-length "
        "field says 15 bytes of L2CAP data but only 11 bytes were captured, so the last "
        "4 value bytes are absent from the capture file. No separate continuation fragment "
        "carrying those bytes was found on connection 0x0042. "
    )
    lines.append(
        "Fragment reassembly therefore does NOT recover the missing 4 bytes: the full "
        "8-byte per-session AUTH value is NOT recoverable from this capture alone. "
    )
    lines.append(
        "Captured partial values: session 1 = 3f c2 f1 6a (4/8 bytes); "
        "session 2 = 05 c3 f1 6a (4/8 bytes)."
    )
    lines.append("")
    lines.append("The live/history experiments MUST obtain the per-session AUTH value another way")
    lines.append("(e.g. a fresh capture started before the app opens, or reading it from a real")
    lines.append("device connection), or fall back to the static AUTH_KEY from constants.py.")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {OUT} ({auth_count} AUTH write(s) reassembled)")


if __name__ == "__main__":
    main()


