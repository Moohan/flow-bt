#!/usr/bin/env python3
lines = open("research/captures/conn_0042.txt", encoding="utf-8").read().splitlines()
times = []
for l in lines:
    if l.startswith("#") and len(l.split()) >= 3:
        try:
            times.append(float(l.split()[2].rstrip("s")))
        except ValueError:
            pass
print("0x0042 first t=%.3f last t=%.3f" % (min(times), max(times)))
after1709 = [l for l in lines if l.startswith("#") and len(l.split()) >= 3 and 1710 < float(l.split()[2].rstrip("s")) < 1829]
print("0x0042 events between 1710-1829:", len(after1709))
for l in after1709[:10]:
    print(" ", l.strip())
before = [l for l in lines if l.startswith("#") and len(l.split()) >= 3 and 1700 < float(l.split()[2].rstrip("s")) < 1710]
print("0x0042 events 1700-1710:", len(before))
for l in before[-5:]:
    print(" ", l.strip())
after1829 = [l for l in lines if l.startswith("#") and len(l.split()) >= 3 and 1830 < float(l.split()[2].rstrip("s")) < 1832]
print("0x0042 events 1830-1832:", len(after1829))
for l in after1829[:6]:
    print(" ", l.strip())
