"""Summarise capture framing ambiguity without Bluetooth or changing the decoder."""

from __future__ import annotations

import math
import struct
from datetime import UTC, datetime
from pathlib import Path

from flow_bt.protocol import (
    HISTORY_RECORD_TYPES,
    HISTORY_TS_FLOOR,
    RECORD_HEADER_SIZE,
    parse_history_records,
)
from tests.replay.fixture_loader import load_fixture

FIXTURES = (
    "history_r10_20261110_2044Z.hex",
    "history_r13_20261112_1103Z.hex",
    "history_appcapture_20261109.hex",
)
TS_HI = int(datetime(2026, 12, 6, tzinfo=UTC).timestamp())


def audit(path: Path) -> None:
    """Count candidate starts independently; report production parser results."""
    fixture = load_fixture(path)
    data = b"".join(n.data for n in fixture.notifications)
    starts = [
        i
        for i in range(len(data) - RECORD_HEADER_SIZE + 1)
        if data[i] in HISTORY_RECORD_TYPES
        and HISTORY_TS_FLOOR <= struct.unpack_from("<I", data, i + 1)[0] <= TS_HI
    ]
    overlaps = sum(
        b - a < RECORD_HEADER_SIZE for a, b in zip(starts, starts[1:])
    )
    records = parse_history_records(data, ts_hi=TS_HI)
    extremes = [r for r in records if abs(r.value) > 1e6]
    nonfinite = sum(not math.isfinite(r.value) for r in records)
    backwards = sum(
        b.timestamp < a.timestamp for a, b in zip(records, records[1:])
    )
    mismatches = sum(n.size != len(n.data) for n in fixture.notifications)
    print(f"{path.name}:")
    print(f"  notifications={len(fixture.notifications)} bytes={len(data)}")
    print(f"  declared-size mismatches={mismatches}")
    print(f"  candidates={len(starts)} overlaps={overlaps} parsed={len(records)}")
    print(f"  extreme={len(extremes)} nonfinite={nonfinite} backwards={backwards}")
    for record in extremes:
        print(
            f"  offset={record.offset} type=0x{record.record_type:02x} "
            f"timestamp={record.timestamp} value={record.value:.6g}"
        )


def main() -> None:
    root = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
    for name in FIXTURES:
        audit(root / name)


if __name__ == "__main__":
    main()
