"""Audit candidate history framing and COMMAND parameters in hex fixtures."""

from __future__ import annotations

import argparse
import math
import struct
from collections import Counter, defaultdict
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from statistics import median

from flow_bt.protocol import (
    HISTORY_RECORD_TYPES,
    HISTORY_TS_FLOOR,
    RECORD_HEADER_SIZE,
    HistoryRecord,
    parse_history_records,
)
from tests.replay.fixture_loader import load_fixture

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = (
    "history_r10_20261110_2044Z.hex",
    "history_r13_20261112_1103Z.hex",
    "history_appcapture_20261109.hex",
)
TS_HI = int(datetime(2026, 12, 6, tzinfo=UTC).timestamp())


def command_inventory(values: list[bytes]) -> tuple[Counter[str], list[int]]:
    """Group commands by exact bytes, except five-byte 06 parameters."""
    counts: Counter[str] = Counter()
    parameters: list[int] = []
    for value in values:
        if len(value) == 5 and value[0] == 6:
            counts["06 + 4 bytes"] += 1
            parameters.append(int.from_bytes(value[1:], "little"))
        else:
            counts[value.hex(" ")] += 1
    return counts, parameters


def audit(path: Path, ts_hi: int = TS_HI, *, channels: bool = False) -> None:
    """Count candidate starts independently; report production parser results."""
    fixture = load_fixture(path)
    data = b"".join(n.data for n in fixture.notifications)
    starts = [
        i
        for i in range(len(data) - RECORD_HEADER_SIZE + 1)
        if data[i] in HISTORY_RECORD_TYPES
        and HISTORY_TS_FLOOR <= struct.unpack_from("<I", data, i + 1)[0] <= ts_hi
    ]
    overlaps = sum(b - a < RECORD_HEADER_SIZE for a, b in pairwise(starts))
    records = parse_history_records(data, ts_hi=ts_hi)
    extremes = [r for r in records if abs(r.value) > 1e6]
    nonfinite = sum(not math.isfinite(r.value) for r in records)
    backwards = sum(b.timestamp < a.timestamp for a, b in pairwise(records))
    mismatches = sum(n.size != len(n.data) for n in fixture.notifications)
    covered = sum(RECORD_HEADER_SIZE + len(r.extra) for r in records)
    print(f"{path.name}:")
    print(f"  notifications={len(fixture.notifications)} bytes={len(data)}")
    print(f"  declared-size mismatches={mismatches}")
    print(f"  candidates={len(starts)} overlaps={overlaps} parsed={len(records)}")
    print(f"  heuristic accounted bytes={covered} unassigned={len(data) - covered}")
    print(f"  extreme={len(extremes)} nonfinite={nonfinite} backwards={backwards}")
    for record in extremes:
        print(
            f"  offset={record.offset} type=0x{record.record_type:02x} "
            f"timestamp={record.timestamp} value={record.value:.6g}"
        )
    counts, params = command_inventory([w.data for w in fixture.command_writes])
    if counts:
        print(f"  COMMAND writes={dict(counts)}")
    if params:
        print(f"  06 parameters={len(params)} unique={len(set(params))}")
        print(f"  monotonic={all(a <= b for a, b in pairwise(params))}")
    if channels:
        print_channel_summary(records)


def print_channel_summary(records: list[HistoryRecord]) -> None:
    """Describe candidate groups; never assign pollutants from values alone."""
    groups: dict[int, list[HistoryRecord]] = defaultdict(list)
    for record in records:
        groups[record.record_type].append(record)
    for kind, group in sorted(groups.items()):
        values = [r.value for r in group if math.isfinite(r.value)]
        spacing = [b.timestamp - a.timestamp for a, b in pairwise(group)]
        extras = Counter(len(r.extra) for r in group)
        stats = (
            f"{min(values):.6g}/{median(values):.6g}/{max(values):.6g}"
            if values else "n/a"
        )
        print(
            f"  type=0x{kind:02x} count={len(group)} "
            f"finite min/median/max={stats} extra lengths={dict(extras)} "
            f"median spacing={median(spacing) if spacing else 'n/a'}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", nargs="*", type=Path)
    parser.add_argument("--ts-hi", type=int, default=TS_HI)
    parser.add_argument(
        "--channels", action="store_true", help="Unmapped type summaries"
    )
    args = parser.parse_args()
    for path in args.fixtures or [ROOT / "tests/fixtures" / name for name in FIXTURES]:
        audit(path, args.ts_hi, channels=args.channels)


if __name__ == "__main__":
    main()
