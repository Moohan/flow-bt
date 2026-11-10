#!/usr/bin/env python3
"""Deeper look at the history record structure.

Parses the concatenated session-1 notification stream assuming each record
starts with a 1-byte type immediately before a 4-byte LE timestamp (pattern
?? ?? f1 6a in the Nov-2026 range). Prints the type-byte distribution and a
few sample records interpreted as type+ts+float32, plus the session-2 tail
(possible end marker).
"""
from __future__ import annotations

import struct
from collections import Counter

import sys
sys.path.insert(0, "research")
from extract_history_notifications import extract_btsnoop  # noqa: E402

TS_LO, TS_HI = 0x6AF10000, 0x6AF30000


def is_ts(b, i):
    if i + 4 > len(b):
        return False
    return TS_LO <= struct.unpack_from("<I", b, i)[0] <= TS_HI


def f32(b, i):
    return struct.unpack_from("<f", b, i)[0]


def main() -> int:
    notifies = extract_btsnoop("research/captures/plume_app_full_20261109.btsnoop")
    s1 = b"".join(n["val"] for n in notifies if n["ts"] < 1710 * 1e6)
    s2 = b"".join(n["val"] for n in notifies if n["ts"] > 1829 * 1e6)

    for name, stream in (("SESSION 1", s1), ("SESSION 2", s2)):
        ts_positions = [i for i in range(len(stream) - 3) if is_ts(stream, i)]
        types = [stream[p - 1] for p in ts_positions if p >= 1]
        print(f"\n===== {name}: {len(ts_positions)} records =====")
        print("type-byte distribution (byte before each timestamp):")
        for t, c in Counter(types).most_common():
            print(f"   type=0x{t:02x} ({t}) count={c}")
        print("first 8 records (type, ts, value1 float32, next bytes):")
        for p in ts_positions[:8]:
            t = stream[p - 1] if p >= 1 else None
            v1 = f32(stream, p + 4)
            print(f"   type=0x{t:02x} ts={struct.unpack_from('<I', stream, p)[0]:#010x} "
                  f"v1={v1:.4f}  bytes={stream[p:p+12].hex(' ')}")
    # session 2 tail (possible end marker)
    print("\nSESSION 2 last 24 bytes:", s2[-24:].hex(" "))
    print("SESSION 1 last 24 bytes:", s1[-24:].hex(" "))
    return 0


if __name__ == "__main__":
    sys.exit(main())
