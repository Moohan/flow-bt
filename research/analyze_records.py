#!/usr/bin/env python3
"""Analyze the history record stream from the extracted btsnoop notifications.

Concatenates the ATT notification VALUES (handle 0x0028) from the Nov 9 capture
in capture order, session by session, and locates the 4-byte little-endian
timestamp-like fields (pattern ?? ?? f1 6a / ?? ?? c1 f1 6a / ?? ?? c3 f1 6a,
i.e. values in the Nov 2026 Unix-seconds range) to infer record framing.
"""
from __future__ import annotations

import struct
import sys

sys.path.insert(0, "research")
from extract_history_notifications import extract_btsnoop  # noqa: E402

DATA = 0x0028
# A Nov-2026 Unix-seconds LE value looks like bytes ?? ?? f1 6a / c1 f1 6a / c3 f1 6a
TS_LO, TS_HI = 0x6AF10000, 0x6AF30000


def is_timestamp(b: bytes, i: int) -> bool:
    if i + 4 > len(b):
        return False
    v = struct.unpack_from("<I", b, i)[0]
    return TS_LO <= v <= TS_HI


def main() -> int:
    notifies = extract_btsnoop("research/captures/plume_app_full_20261109.btsnoop")
    # split into sessions at the big time gap (session 1 ends t=1680.747, session 2 starts t=1853.646)
    s1 = [n for n in notifies if n["ts"] < 1710 * 1e6]
    s2 = [n for n in notifies if n["ts"] > 1829 * 1e6]
    for name, grp in (("SESSION 1", s1), ("SESSION 2", s2)):
        stream = b"".join(n["val"] for n in grp)
        positions = [i for i in range(len(stream) - 3) if is_timestamp(stream, i)]
        print(f"\n===== {name}: {len(grp)} notifications, {len(stream)} stream bytes, "
              f"{len(positions)} timestamp fields =====")
        if not positions:
            continue
        gaps = [positions[i + 1] - positions[i] for i in range(len(positions) - 1)]
        from collections import Counter
        print(f"first ts pos={positions[0]}  stream[0:16]={stream[:16].hex(' ')}")
        print(f"last  ts pos={positions[-1]} stream[-16:]={stream[-16:].hex(' ')}")
        print("gap histogram (bytes between consecutive timestamp starts):")
        for g, c in Counter(gaps).most_common():
            print(f"   gap={g:3d}  count={c}")
        # show the bytes around the first few timestamps
        for p in positions[:6]:
            print(f"   pos={p:4d}  {stream[max(0,p-2):p+12].hex(' ')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
