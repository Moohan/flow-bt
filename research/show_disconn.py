#!/usr/bin/env python3
lines = open("research/captures/events_out.txt", encoding="utf-8").read().splitlines()
for l in lines:
    p = l.split()
    if len(p) > 1 and p[1] == "0x05":
        print(l)
