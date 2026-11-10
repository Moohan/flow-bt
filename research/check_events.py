#!/usr/bin/env python3
lines = open("research/captures/events_out.txt", encoding="utf-8").read().splitlines()
print("total", len(lines))
for l in lines[:6]:
    print(repr(l))
evt3e = [l for l in lines if len(l.split()) > 1 and l.split()[1] == "0x3e"]
print("evt3e count", len(evt3e))
for l in evt3e[:10]:
    print(repr(l))
# also show distinct evt codes
from collections import Counter
c = Counter()
for l in lines:
    p = l.split()
    if len(p) > 1:
        c[p[1]] += 1
print("evt codes:", dict(c))
