#!/usr/bin/env python3
"""
Task 1: analyse auth mailbox values from auth_auto_20261110_134009Z.csv.
- bytes 0-1 (LE uint16): rate vs real time (1 Hz hypothesis)
- bytes 2-3: constant per day
- bytes 4-5: random per session
- bytes 6-7: slow counter, rate estimate
Prints tables for the findings doc.
"""
import csv
from datetime import datetime, timezone
from pathlib import Path

rows = []
with open("research/captures/auth_auto_20261110_134009Z.csv", newline="") as f:
    for r in csv.DictReader(f):
        if r["mailbox_hex"] == "ERROR":
            continue
        b = bytes(int(x, 16) for x in r["mailbox_hex"].split())
        t = datetime.fromisoformat(r["utc"].replace("Z", "+00:00"))
        rows.append(dict(cycle=int(r["cycle"]), t=t, b=b,
                         u01=int.from_bytes(b[0:2], "little"),
                         u67=int.from_bytes(b[6:8], "little")))

print("=== Per-cycle auth values (successful cycles only) ===")
print(f"{'cyc':>4} {'UTC':<28} {'u0-1':>6} {'hex0-1':>9} {'u6-7':>6} {'hex6-7':>9} {'b2-3':>5} {'b4-5':>10}")
prev = None
for r in rows:
    if prev:
        dt = (r["t"] - prev["t"]).total_seconds()
        du01 = r["u01"] - prev["u01"]
        du67 = r["u67"] - prev["u67"]
        print(f"{r['cycle']:>4} {r['t'].isoformat():<28} {r['u01']:>6} {r['b'][0:2].hex(' '):>9} "
              f"{r['u67']:>6} {r['b'][6:8].hex(' '):>9} {r['b'][2:4].hex(' '):>5} {r['b'][4:6].hex(' '):>10}  "
              f"dt={dt:7.0f}s du0-1={du01:>4} rate0-1={du01/dt:.3f}/s du6-7={du67:>3}")
    else:
        print(f"{r['cycle']:>4} {r['t'].isoformat():<28} {r['u01']:>6} {r['b'][0:2].hex(' '):>9} "
              f"{r['u67']:>6} {r['b'][6:8].hex(' '):>9} {r['b'][2:4].hex(' '):>5} {r['b'][4:6].hex(' '):>10}")
    prev = r

# Linear fit of u0-1 vs epoch seconds
ts = [(r["t"].timestamp(), r["u01"]) for r in rows]
n = len(ts)
sx = sum(t for t, _ in ts); sy = sum(v for _, v in ts)
sxx = sum(t * t for t, _ in ts); sxy = sum(t * v for t, v in ts)
slope = (n * sxy - sx * sy) / (n * sxx - sx * sx)
intercept = (sy - slope * sx) / n
# correlation
meanx = sx / n; meany = sy / n
num = sum((t - meanx) * (v - meany) for t, v in ts)
den = (sum((t - meanx) ** 2 for t, _ in ts) * sum((v - meany) ** 2 for _, v in ts)) ** 0.5
r = num / den if den else 0
print()
print(f"Successful cycles: {n}")
print(f"Linear fit u0-1 = {slope:.4f} * epoch_s + {intercept:.2f}")
print(f"Pearson r (u0-1 vs UTC time): {r:.4f}")
print(f"Implied rate: {slope:.4f} counts/sec (1 Hz hypothesis -> slope ~1.0)")
# bytes 6-7 rate over full span
tspan = (rows[-1]["t"] - rows[0]["t"]).total_seconds()
d67 = rows[-1]["u67"] - rows[0]["u67"]
print(f"Bytes 6-7: {rows[0]['u67']} @ {rows[0]['t'].isoformat()} -> {rows[-1]['u67']} @ {rows[-1]['t'].isoformat()}")
print(f"Bytes 6-7 rate: {d67 / tspan:.5f} counts/sec = 1 count per {tspan / d67:.0f} s")
