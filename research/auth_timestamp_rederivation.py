#!/usr/bin/env python3
"""
Stage 1 (R13) — Offline re-derivation of the 8-byte AUTH payload as dual uint32
time fields. No hardware is touched; all inputs are files on disk.

New model (accepted for R13, see r13_task.md background):
  bytes 0-3 : unix seconds,    uint32 little-endian
  bytes 4-7 : ms since UTC midnight, uint32 little-endian
Invariant (16 of 16 documented samples): ms_today // 1000 == unix_seconds % 86400

Sources scanned (read-only; research/captures/ is gitignored and never committed):
  - research/captures/auth_auto_20261110_134009Z.csv   R7 auto-harvest (12 successful cycles)
  - research/captures/auth_read_probe_*.log            Nov 10 hardware mailbox reads
  - research/captures/auth_replay_*.log                Nov 10 replay runs
  - research/captures/*mailbox*.log                    any other logged mailbox value
  - documented samples quoted in the 12-Nov reviews + R12 handoff
    (R10 AUTH writes: bytes 0-3 only, bytes 4-7 were never quoted on disk;
     R12 mailbox: full 8 bytes, quoted in docs/handoffs/R12.md)

For every complete 8-byte sample both byte orders of bytes 4-7 are tried
(wire = little-endian; integer/big-endian = the "stored in integer order"
possibility) and the invariant is reported per sample as pass/fail.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

CAPTURES = Path("research/captures")
HEX8 = re.compile(r"\b([0-9a-fA-F]{2}(?: [0-9a-fA-F]{2}){7})\b")
TS_LOG = re.compile(r"\[(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?)Z\]")
TS_LINE = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?)Z")


@dataclass(frozen=True)
class Sample:
    value: str
    when: datetime | None
    source: str
    complete: bool


def parse_ts(text: str) -> datetime | None:
    # text is the regex capture group: no trailing "Z"
    for pat in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text, pat).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def scan_log(path: Path) -> list[Sample]:
    """Regex-scan a log file for timestamped 8-byte hex values."""
    samples: list[Sample] = []
    for line in path.read_text(errors="replace").splitlines():
        m = TS_LOG.search(line) or TS_LINE.search(line)
        when = parse_ts(m.group(1)) if m else None
        hm = HEX8.search(line)
        if hm:
            samples.append(Sample(hm.group(1), when, path.name, True))
    return samples


def parse_csv(path: Path) -> list[Sample]:
    samples: list[Sample] = []
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            hexstr = (row.get("mailbox_hex") or "").strip()
            if hexstr == "ERROR" or not hexstr:
                continue
            b = bytes(int(x, 16) for x in hexstr.split())
            if len(b) != 8:
                continue
            when = parse_ts(row["utc"].strip().removesuffix("Z"))
            samples.append(
                Sample(
                    hexstr,
                    when,
                    "auth_auto_20261110_134009Z.csv (R7 auto-harvest)",
                    True,
                )
            )
    return samples


def u32(b: bytes, order: str) -> int:
    return int.from_bytes(b, order)


def fmt_tod(seconds: int) -> str:
    return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"


def decode(b: bytes) -> dict:
    """Decode one 8-byte sample under the new model; try both orders of bytes 4-7."""
    unix = u32(b[0:4], "little")
    tod_unix = unix % 86400
    result: dict = {
        "unix": unix,
        "utc": datetime.fromtimestamp(unix, tz=timezone.utc),
        "tod_unix": tod_unix,
        "tod_unix_str": fmt_tod(tod_unix),
        "attempts": [],
    }
    for order in ("little", "big"):
        ms = u32(b[4:8], order)
        result["attempts"].append(
            {
                "order": order,
                "ms": ms,
                "tod_from_ms_s": ms // 1000,
                "subsecond_ms": ms % 1000,
                "ok": (ms // 1000) == tod_unix,
            }
        )
    result["ok"] = any(a["ok"] for a in result["attempts"])
    result["fit_order"] = next((a["order"] for a in result["attempts"] if a["ok"]), None)
    return result


def main() -> int:
    samples: list[Sample] = []

    # 1) capture parsers / logged mailbox values on disk
    csv_path = CAPTURES / "auth_auto_20261110_134009Z.csv"
    if csv_path.exists():
        samples.extend(parse_csv(csv_path))
    for path in sorted(CAPTURES.glob("auth_read_probe_*.log")):
        samples.extend(scan_log(path))
    for path in sorted(CAPTURES.glob("auth_replay_*.log")):
        samples.extend(scan_log(path))
    for path in sorted(CAPTURES.glob("*mailbox*.log")):
        samples.extend(scan_log(path))

    # 2) documented samples quoted in reviews / handoffs: bytes 0-3 known,
    #    bytes 4-7 are not available on disk (capture-analysis-2.md does not
    #    quote the 8-byte AUTH response values) -> partial entries
    documented_partial = [
        (
            "6e 81 f3 6a",
            "R10 btsnoop session-1 AUTH write (bytes 0-3 only; bytes 4-7 not quoted on disk)",
            "docs/research/capture-analysis-2.md + ChatGPT-review-12-Nov.md §2.1",
        ),
        (
            "ce 81 f3 6a",
            "R10 btsnoop session-2 AUTH write (bytes 0-3 only; bytes 4-7 not quoted on disk)",
            "docs/research/capture-analysis-2.md + ChatGPT-review-12-Nov.md §2.1",
        ),
    ]
    for value, src, cite in documented_partial:
        samples.append(Sample(value, None, f"{src} [{cite}]", False))

    # 3) documented full sample from R12 Stage 3 (quoted in docs/handoffs/R12.md;
    #    the original gitignored log auth_mailbox_20261111_155450Z.txt is not on disk)
    samples.append(
        Sample(
            "42 8b f4 6a 48 7b 58 03",
            datetime(2026, 11, 11, 15, 53, 20, tzinfo=timezone.utc),
            "R12 Stage 3 logged mailbox (quoted in docs/handoffs/R12.md §Stage 3)",
            True,
        )
    )

    # de-dupe identical (value, source) readings, keep first timestamp
    seen: set[tuple[str, str]] = set()
    uniq: list[Sample] = []
    for s in samples:
        key = (s.value, s.source)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(s)

    print(f"=== AUTH payload re-derivation: {len(uniq)} unique samples ===\n")
    print(
        f"{'#':>2} {'captured (UTC)':<27} {'wire bytes':<23} {'unix (LE)':<12} "
        f"{'decoded UTC':<27} {'ms-field tod':<16} {'sub-ms':<6} {'fit order':<9} {'lag vs capture':<15} {'invariant':<10}"
    )
    passes = 0
    for i, s in enumerate(uniq, 1):
        b = bytes(int(x, 16) for x in s.value.split())
        if len(b) != 8:
            print(
                f"{i:>2} {s.when.isoformat() if s.when else '-':<27} {s.value:<23} "
                f"{'PARTIAL (4 bytes)':<12} {'-':<27} {'-':<16} {'-':<6} {'-':<9} {'-':<15} {'N/A':<10}  [{s.source}]"
            )
            continue
        d = decode(b)
        lag = ""
        if s.when is not None:
            delta = (s.when - d["utc"]).total_seconds()
            lag = f"{delta:+.0f}s"
        fit = d["fit_order"] or "-"
        attempt = next(
            (a for a in d["attempts"] if a["order"] == fit),
            d["attempts"][0] if d["attempts"] else {},
        )
        if attempt.get("ok"):
            ms_tod = (
                f"{fmt_tod(attempt['tod_from_ms_s'])}.{attempt['subsecond_ms']:03d}"
            )
        else:
            ms_tod = f"{attempt.get('tod_from_ms_s', '-')}s (mismatch)"
        status = "PASS" if d["ok"] else "FAIL"
        if d["ok"]:
            passes += 1
        print(
            f"{i:>2} {s.when.isoformat() if s.when else '-':<27} {s.value:<23} {d['unix']:<12} "
            f"{d['utc'].isoformat():<27} {ms_tod:<16} {attempt.get('subsecond_ms', '-'):<6} "
            f"{fit:<9} {lag:<15} {status:<10}  [{s.source}]"
        )
        if not d["ok"]:
            other = next((a for a in d["attempts"] if a["order"] != fit), None)
            if other:
                print(
                    f"{'':>2} {'':<27} {'':<23} {'':<12} {'':<27} "
                    f"alt({other['order']}): tod={other['tod_from_ms_s']}s sub={other['subsecond_ms']} ok={other['ok']}"
                )

    complete = sum(1 for s in uniq if s.complete)
    print(
        f"\n=== Summary: {passes}/{complete} complete samples satisfy "
        f"ms_today // 1000 == unix % 86400 "
        f"({len(uniq) - complete} partial: bytes 0-3 only, ms field unavailable) ==="
    )
    if passes != complete:
        print("Non-passing complete samples are findings — see table above; investigate before proceeding.")
    return 0 if passes == complete else 1


if __name__ == "__main__":
    raise SystemExit(main())

