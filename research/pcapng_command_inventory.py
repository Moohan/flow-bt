#!/usr/bin/env python3
"""
Task 2: from pcapng_inventory.txt, extract every ATT write to COMMAND handle 0x0025
and report what device->phone traffic followed within 2 seconds.
"""
import re
from pathlib import Path

lines = Path("research/captures/pcapng_inventory.txt").read_text(encoding="utf-16").splitlines()
rows = []
for ln in lines:
    if not ln.strip() or ln.startswith(("total", "----", "ms dir")):
        continue
    toks = ln.split()
    if len(toks) < 5 or not toks[0].isdigit():
        continue
    ms = int(toks[0]); direction = toks[1]; op = toks[2]
    idx = 3
    handle = ""; value = ""
    if idx < len(toks) and re.fullmatch(r"0x[0-9a-fA-F]{4}", toks[idx]):
        handle = toks[idx]; idx += 1
    # value tokens until True/False
    val_tokens = []
    while idx < len(toks) and toks[idx] not in ("True", "False"):
        val_tokens.append(toks[idx]); idx += 1
    value = " ".join(val_tokens)
    trunc = toks[idx] if idx < len(toks) else ""
    rows.append(dict(ms=ms, dir=direction, op=op, handle=handle, value=value, trunc=trunc))

writes = [r for r in rows if r["op"] == "WRITE_REQ" and r["handle"] == "0x2500"]
print(f"WRITE_REQ to COMMAND 0x0025: {len(writes)}")
from collections import Counter
cats = Counter()
for w in writes:
    v = w["value"]
    if v == "02":
        cats["02 (ACTIVATE)"] += 1
    elif v == "01 05 00":
        cats["01 05 00"] += 1
    elif v.startswith("06 "):
        cats["06 <params> (TRUNCATED)" if w["trunc"] == "True" else "06 <params> (complete)"] += 1
    else:
        cats[f"other: {v}"] += 1
print("Value categories:")
for k, c in cats.most_common():
    print(f"  {c:4d}  {k}")
print("=" * 110)
for i, w in enumerate(writes):
    print(f"\n--- WRITE #{i+1} t+{w['ms']}ms {'(TRUNCATED)' if w['trunc'] == 'True' else ''} ---")
    print(f"  TX WRITE_REQ handle=0x0025 value={w['value']}")
    window = [r for r in rows if r["dir"] == "RX" and w["ms"] < r["ms"] <= w["ms"] + 2000]
    for r in window:
        tag = ""
        if r["op"] == "HV_INDICATION":
            tag = " <<< INDICATION to COMMAND (ack)"
        elif r["op"] == "HV_NOTIFICATION":
            tag = " <<< DATA notification"
        elif r["op"] == "WRITE_RSP":
            tag = " <<< write accepted"
        print(f"  t+{r['ms']}ms RX {r['op']:<16} handle={r['handle']:<8} val={r['value']:<30} trunc={r['trunc']}{tag}")
    if not window:
        print("  (no device->phone traffic within 2s)")
    data_follows = any(r["op"] == "HV_NOTIFICATION" for r in window)
    ind_follows = any(r["op"] == "HV_INDICATION" for r in window)
    print(f"  => DATA within 2s: {data_follows}, INDICATION within 2s: {ind_follows}")
