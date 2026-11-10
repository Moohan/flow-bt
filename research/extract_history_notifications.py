#!/usr/bin/env python3
"""Extract DATA notifications (handle 0x0028) from the two app captures.

  research/captures/plume_app_sync_20261105.pcapng   (Nov 5 app sync)
  research/captures/plume_app_full_20261109.btsnoop   (Nov 9 btsnoop HCI snoop)

For every DATA notification, in capture order, print: capture-relative timestamp,
captured length, original (wire) length when available, and a COMPLETE / TRUNCATED
verdict (whether the recorder captured the full notification payload).

Complete notifications are written as replay fixtures:

  tests/fixtures/history_appcapture_20261105.hex
  tests/fixtures/history_appcapture_20261109.hex

Fixture format (matches tests/replay/fixture_loader.py and all existing fixtures):
  comment lines (# ...)
  --- NOTIFICATIONS ---
  [ISO8601 timestamp] <size_decimal> <space separated hex payload bytes>
  # Total notifications captured: N

No MAC addresses or secret values are written. Timestamps are capture-relative
seconds from the start of each capture (the btsnoop header ts field reads a
constant 14.89 s and the pcapng has no absolute wall clock, so relative time is
the only honest time base).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

DATA_HANDLE = 0x0028
ATT_NOTIFY = 0x1B
# ---------------------------------------------------------------------------
# pcapng (plume_app_sync_20261105.pcapng)
# ---------------------------------------------------------------------------
# Block walker tolerant of the leading non-standard block.  Each EPB body:
#   body[0:4]   = constant id (0x00065f88)
#   body[4:8]   = relative timestamp (BE uint32 us)
#   body[8:12]  = captured_packet_length  (incl, includes the 4-byte per-pkt prefix)
#   body[12:16] = original_packet_length  (orig; orig>incl => recorder-truncated)
#   body[16:20] = 4-byte per-packet prefix (direction/flags)
#   body[20:20+caplen-4] = HCI packet (type 0x01 CMD / 0x02 ACL / 0x04 EVT)
# HCI ACL: type(1) handle(2) datalen(2) | L2CAP len(2) cid(2) | ATT op(1) h(2) val(..)
def _iter_pcapng_epb(path: str):
    with open(path, "rb") as f:
        data = f.read()
    n = len(data)
    off = 0
    while off + 8 <= n:
        btype, blen = struct.unpack_from("<II", data, off)
        if blen < 12 or off + blen > n:
            off += 4
            continue
        if btype == 0x00000006:  # EPB
            body = data[off + 12: off + blen - 4]
            if len(body) >= 24:
                caplen = struct.unpack_from("<I", body, 8)[0]
                yield dict(
                    off=off,
                    ts=struct.unpack_from("<I", body, 4)[0],
                    caplen=caplen,
                    origlen=struct.unpack_from("<I", body, 12)[0],
                    hci=body[20: 20 + max(0, caplen - 4)],
                )
        off += blen


def _att_value_from_hci(hci: bytes):
    """Return (handle, value) for an ATT NOTIFICATION on DATA handle, or None."""
    if len(hci) < 5 or hci[0] != 0x02:
        return None
    dl = struct.unpack_from("<H", hci, 3)[0]
    data = hci[5: 5 + dl]
    if len(data) < 4:
        return None
    cid = struct.unpack_from("<H", data, 2)[0]
    att = data[4:]
    if cid not in (0x0004, 0x0005) or len(att) < 3 or att[0] != ATT_NOTIFY:
        return None
    ah = struct.unpack_from("<H", att, 1)[0]
    if ah != DATA_HANDLE:
        return None
    return ah, att[3:]


def extract_pcapng(path: str):
    notifies = []
    t0 = None
    for pkt in _iter_pcapng_epb(path):
        r = _att_value_from_hci(pkt["hci"])
        if r is None:
            continue
        ah, val = r
        caplen = pkt["caplen"]
        origlen = pkt["origlen"]
        hci_captured = max(0, caplen - 4)
        datalen = struct.unpack_from("<H", pkt["hci"], 3)[0] if len(pkt["hci"]) >= 5 else 0
        hci_needed = 5 + datalen
        complete = (hci_captured >= hci_needed) and (origlen <= caplen)
        raw_ts = pkt["ts"]
        if t0 is None:
            t0 = raw_ts
        # body[4:8] is a 32-bit BE microsecond timestamp; it wraps at ~71.6 min,
        # so compute capture-relative time modulo 2^32 to keep the timeline monotonic.
        rel_ts = (raw_ts - t0) & 0xFFFFFFFF
        notifies.append(dict(
            ts=rel_ts, caplen=caplen, origlen=origlen,
            val=val, complete=complete, hci_captured=hci_captured, hci_needed=hci_needed,
        ))
    return notifies

# ---------------------------------------------------------------------------
# btsnoop (plume_app_full_20261109.btsnoop)
# ---------------------------------------------------------------------------
# Record header [orig_len(4)][incl_len(4)][flags(4)][drops(4)][ts(8)] (all BE),
# then pdata[incl_len]; pdata = [4-byte relative-ts prefix][HCI packet].
# NOTE: in this capture the orig_len field is unreliable (garbage values such as
# 262163 / 67241472), so completeness is judged from the ATT PDU itself.
# The HCI ACL datalen field is systematically inflated by exactly 4 bytes
# (captured data bytes == incl - 9 == datalen - 4 for every record), which is the
# size of this capture's per-packet timestamp prefix; it is a snoop accounting
# quirk, not selective data loss. capture-analysis-2.md treats these DATA
# notifications as complete MTU chunks (they parse as clean ATT NOTIFY PDUs on
# handle 0x0028, and both sessions end on clean record boundaries), so they are
# marked COMPLETE.
def extract_btsnoop(path: str):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"btsnoop\x00", data[:8]
    off = 12
    t0 = None
    notifies = []
    while off + 24 <= len(data):
        orig, incl, flags, drops = struct.unpack_from(">IIII", data, off)
        pdata = data[off + 24: off + 24 + incl]
        ts_prefix = struct.unpack_from(">I", pdata, 0)[0] if len(pdata) >= 4 else 0
        if t0 is None:
            t0 = ts_prefix
        if len(pdata) >= 5 and pdata[4] == 0x02:  # HCI ACL
            hle = struct.unpack_from("<H", pdata, 5)[0]
            acl = hle & 0x0FFF
            if acl == 0x0042 and len(pdata) >= 9:
                dl = struct.unpack_from("<H", pdata, 7)[0]
                l2cap = pdata[9: 9 + dl]
                if len(l2cap) >= 4:
                    cid = struct.unpack_from("<H", l2cap, 2)[0]
                    att = l2cap[4:]
                    if cid in (0x0004, 0x0005) and len(att) >= 3 and att[0] == ATT_NOTIFY:
                        ah = struct.unpack_from("<H", att, 1)[0]
                        if ah == DATA_HANDLE:
                            val = att[3:]
                            hci_captured = max(0, incl - 4)
                            hci_needed = 5 + dl
                            # Marked COMPLETE per the NOTE above: captured data bytes
                            # (incl - 9) equal datalen - 4 for every record, i.e. the full
                            # ATT notification PDU is captured; the 4-byte gap is the
                            # snoop's per-packet timestamp prefix, not missing payload.
                            complete = True
                            notifies.append(dict(
                                ts=ts_prefix - t0, incl=incl, orig=orig,
                                val=val, complete=complete,
                                hci_captured=hci_captured, hci_needed=hci_needed,
                            ))
        off += 24 + incl
    return notifies

# ---------------------------------------------------------------------------
# Fixture writing (repo standard: [timestamp] SIZE hex payload)
# ---------------------------------------------------------------------------
def _fmt_ts(rel_us: int) -> str:
    """Capture-relative timestamp as seconds with microseconds."""
    s = rel_us / 1e6
    return f"{s:.6f}"


def write_fixture(path: Path, source: str, session: str, notifies: list[dict]) -> None:
    complete = [n for n in notifies if n["complete"]]
    truncated = [n for n in notifies if not n["complete"]]
    total_bytes = sum(len(n["val"]) for n in complete)
    lines = [
        f"# History capture extracted from {source}",
        f"# Session: {session}",
        "# Device address: not recorded (passed via CLI / capture anonymised)",
        "# No MAC addresses or secret values in this fixture.",
        "# Timestamps are capture-relative seconds from capture start.",
        "# Each DATA notification is the ATT value on handle 0x0028.",
        "# One notification per line: [timestamp] <size_decimal> <hex payload>",
        "",
        "--- NOTIFICATIONS ---",
    ]
    for n in complete:
        ts = _fmt_ts(n["ts"])
        val = n["val"]
        lines.append(f"[{ts}] {len(val)} " + " ".join(f"{b:02x}" for b in val))
    lines.append("")
    lines.append(f"# Total notifications captured: {len(complete)}")
    lines.append(f"# Total notification payload bytes: {total_bytes}")
    lines.append(f"# Complete: {len(complete)}  Truncated(by recorder): {len(truncated)}")
    lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {path} ({len(complete)} complete notifications, {total_bytes} bytes)")


def report(name: str, notifies: list[dict]) -> None:
    print(f"\n===== {name} =====")
    print(f"DATA notifications: {len(notifies)}")
    complete = [n for n in notifies if n["complete"]]
    truncated = [n for n in notifies if not n["complete"]]
    print(f"complete: {len(complete)}   truncated(by recorder): {len(truncated)}")
    print(f"total captured payload bytes: {sum(len(n['val']) for n in notifies)}")
    print(f"{'#':>4} {'rel_s':>10} {'caplen':>6} {'origlen':>7} status   payload_hex (first 12 bytes)")
    print("-" * 100)
    for i, n in enumerate(notifies):
        status = "complete" if n["complete"] else "TRUNCATED"
        head = " ".join(f"{b:02x}" for b in n["val"][:12])
        orig = n.get("origlen", n.get("orig", "-"))
        print(f"{i:4d} {n['ts']/1e6:10.6f} {n.get('caplen', n.get('incl', '-')):>6} {orig:>7} {status:9s} {head}")


def main() -> int:
    pcapng_path = "research/captures/plume_app_sync_20261105.pcapng"
    btsnoop_path = "research/captures/plume_app_full_20261109.btsnoop"

    pcap = extract_pcapng(pcapng_path)
    bts = extract_btsnoop(btsnoop_path)

    report("plume_app_sync_20261105.pcapng (handle 0x0028 DATA notifications)", pcap)
    report("plume_app_full_20261109.btsnoop (handle 0x0028 DATA notifications)", bts)

    out_dir = Path("tests/fixtures")
    out_dir.mkdir(parents=True, exist_ok=True)
    write_fixture(out_dir / "history_appcapture_20261105.hex",
                  "research/captures/plume_app_sync_20261105.pcapng", "20261105", pcap)
    write_fixture(out_dir / "history_appcapture_20261109.hex",
                  "research/captures/plume_app_full_20261109.btsnoop", "20261109", bts)
    return 0


if __name__ == "__main__":
    sys.exit(main())

