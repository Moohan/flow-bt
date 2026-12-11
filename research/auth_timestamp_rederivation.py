"""Verify documented AUTH time vectors without local captures or hardware."""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

EXPECTED_ROWS = 18  # 17 historical table rows plus the R13 generated vector
DOCUMENT = Path(__file__).resolve().parents[1] / "docs/research/auth-value-structure.md"


def decode(payload: bytes) -> tuple[int, int, bool]:
    """Return Unix seconds, milliseconds and the observed UTC invariant."""
    if len(payload) != 8:
        raise ValueError("Expected exactly eight AUTH bytes")
    unix, ms = struct.unpack("<II", payload)
    return int(unix), int(ms), ms // 1000 == unix % 86400


def verify_table(
    path: Path = DOCUMENT, *, expected_rows: int = EXPECTED_ROWS
) -> tuple[int, int, int]:
    """Return row count, matching LE rows and matching BE alternatives.

    The canonical evidence table is the sole source; also check that its
    printed decimal fields match the bytes. Do not count partial values.
    """
    total = little = big = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        columns = [part.strip() for part in line.strip("|").split("|")]
        if not columns[0].isdigit():
            continue
        if len(columns) != 10 or int(columns[0]) != total + 1:
            raise ValueError(f"Malformed or out-of-order AUTH table row: {line}")
        payload = bytes.fromhex(columns[3].strip("`"))
        unix, ms, matches = decode(payload)
        if unix != int(columns[4]) or ms != int(columns[6].split()[0]):
            raise ValueError(f"AUTH table row {columns[0]} contradicts wire bytes")
        total += 1
        little += matches
        big += int.from_bytes(payload[4:], "big") // 1000 == unix % 86400
    if total != expected_rows or total == 0:
        raise ValueError(f"Expected {expected_rows} complete rows, found {total}")
    return total, little, big


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", type=Path, default=DOCUMENT)
    parser.add_argument("--expected-rows", type=int, default=EXPECTED_ROWS)
    parser.add_argument("--hex", help="Inspect one additional eight-byte value")
    args = parser.parse_args()
    if args.hex is not None:
        unix, ms, matches = decode(bytes.fromhex(args.hex))
        print(f"unix={unix} ms={ms} UTC invariant={matches}")
        return 0 if matches else 1
    total, little, big = verify_table(args.table, expected_rows=args.expected_rows)
    print(f"Documented complete rows: {total}; LE matches: {little}; BE matches: {big}")
    return 0 if little == total and big == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
