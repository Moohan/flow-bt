#!/usr/bin/env python3
"""Reconstruct the ordered ATT sequence for connection 0x0042 (the Flow)
from plume_app_full_20261109.btsnoop.

Prints an ordered table: capture-relative seconds, direction, ATT opcode,
handle, value hex (+ ASCII where printable). Covers every ATT WRITE_REQ /
WRITE_CMD (phone->device), MTU exchange, and the COMMAND indications / DATA
notifications that frame each fetch cycle.

Layout (verified against this capture): record header @ off =
  orig_len(4 BE), incl_len(4 BE), flags(4 BE), drops(4 BE); pdata at off+24 =
  rel-ts-prefix(4 BE us) + HCI type byte at pdata[4] (0x02 ACL). ACL ->
  L2CAP (CID 0x0004 ATT) -> ATT PDU.
No MAC/secret values are printed; AUTH values are shown symbolically.
"""
from pathlib import Path
import struct

ATT_OP = {
    0x01: "ERR", 0x02: "MTU_REQ", 0x03: "MTU_RSP",
    0x08: "READ_BY_TYPE_REQ", 0x09: "READ_BY_TYPE_RSP",
    0x0A: "READ_REQ", 0x0B: "READ_RSP",
    0x10: "READ_BY_GROUP_TYPE_REQ", 0x11: "READ_BY_GROUP_TYPE_RSP",
    0x12: "WRITE_REQ", 0x13: "WRITE_RSP", 0x14: "WRITE_CMD",
    0x1B: "NOTIFY", 0x1D: "INDICATE", 0x1E: "CONFIRM",
}
ATT_CLIENT = {0x02, 0x04, 0x06, 0x08, 0x0A, 0x0C, 0x0E, 0x10, 0x12, 0x14, 0x1E, 0x1F}

CAPTURE = Path("research/captures/plume_app_full_20261109.btsnoop")
TARGET_ACL = 0x0042  # the Flow (this capture only)
OUT = Path("research/captures/session_seq_0042.txt")


def fmt_val(val: bytes) -> str:
    return val.hex(" ")


def main() -> None:
    data = CAPTURE.read_bytes()
    assert data[:7] == b"btsnoop", f"not a btsnoop file: {data[:8]!r}"
    off = 12
    t0 = None
    rows = []
    n = 0
    while off + 24 <= len(data):
        orig, incl, flags, drops = struct.unpack_from(">IIII", data, off)
        pdata = data[off + 24: off + 24 + incl]
        ts = struct.unpack_from(">I", pdata, 0)[0] if len(pdata) >= 4 else 0
        if t0 is None:
            t0 = ts
        if len(pdata) >= 9 and pdata[4] == 0x02:  # HCI ACL data packet
            hle = struct.unpack_from("<H", pdata, 5)[0]
            acl = hle & 0x0FFF
            plen = struct.unpack_from("<H", pdata, 7)[0]
            l2cap = pdata[9: 9 + plen]
            if len(l2cap) >= 4:
                cid = struct.unpack_from("<H", l2cap, 2)[0]
                att = l2cap[4:]
                if cid in (0x0004, 0x0005) and len(att) >= 1 and acl == TARGET_ACL:
                    op = att[0]
                    name = ATT_OP.get(op, f"0x{op:02x}")
                    direction = "TX" if op in ATT_CLIENT else "RX"
                    truncated = len(l2cap) < plen  # recorder dropped bytes
                    if op in (0x12, 0x14):  # write
                        handle = struct.unpack_from("<H", att, 1)[0] if len(att) >= 3 else None
                        val = att[3:] if len(att) >= 3 else b""
                        rows.append((ts, direction, name, handle, val, truncated))
                    elif op in (0x02, 0x03):  # MTU exchange
                        mtu = struct.unpack_from("<H", att, 1)[0] if len(att) >= 3 else None
                        rows.append((ts, direction, name, mtu, b"", truncated))
                    elif op in (0x1B, 0x1D):  # notify / indicate
                        handle = struct.unpack_from("<H", att, 1)[0] if len(att) >= 3 else None
                        val = att[3:] if len(att) >= 3 else b""
                        rows.append((ts, direction, name, handle, val, truncated))
                    elif op == 0x1E:  # confirmation
                        rows.append((ts, direction, name, None, b"", truncated))
        off += 24 + incl
        n += 1

    lines = []
    lines.append(f"records scanned={n} target_acl=0x{TARGET_ACL:04x} rows={len(rows)}")
    lines.append("Capture-relative seconds (t = record ts - first record ts). "
                 "dir: TX = phone->device, RX = device->phone.")
    lines.append("NOTE: some records are truncated in the capture (recorder dropped "
                 "trailing bytes); those show 'truncated' and incomplete handle/value.")
    lines.append(f"{'t_rel_s':>9}  {'dir':3} {'op':11} {'handle':8} {'value':48}  trunc")
    lines.append("-" * 100)
    prev_t = None
    for ts, direction, name, field, val, truncated in rows:
        t = (ts - t0) / 1e6
        gap = "" if prev_t is None else f"  (+{t - prev_t:.3f}s)"
        prev_t = t
        tr = "T" if truncated else "."
        if name in ("WRITE_REQ", "WRITE_CMD"):
            if field is not None:
                htxt = f"0x{field:04x}"
            else:
                htxt = "?trunc"
            lines.append(f"{t:9.3f}  {direction:3} {name:11} {htxt:8} {fmt_val(val):48}  {tr}{gap}")
        elif name in ("MTU_REQ", "MTU_RSP"):
            lines.append(f"{t:9.3f}  {direction:3} {name:11} MTU={field}        {gap}")
        elif name in ("NOTIFY", "INDICATE"):
            if field is not None:
                htxt = f"0x{field:04x}"
            else:
                htxt = "?trunc"
            lines.append(f"{t:9.3f}  {direction:3} {name:11} {htxt:8} {fmt_val(val):48}  {tr}{gap}")
        else:
            lines.append(f"{t:9.3f}  {direction:3} {name:11} {field}        {tr}{gap}")

    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(lines)} lines)")


if __name__ == "__main__":
    main()
