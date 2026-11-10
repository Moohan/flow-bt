#!/usr/bin/env python3
"""Parse connection/disconnection events from events_out.txt (fields: ts evt sub dir payload)."""
import struct

lines = open("research/captures/events_out.txt", encoding="utf-8").read().splitlines()
for l in lines:
    parts = l.split()
    if len(parts) < 5:
        continue
    try:
        ts = float(parts[0])
    except ValueError:
        continue
    evt = parts[1]
    sub = parts[2]
    dirn = parts[3]
    payload = "".join(parts[4:])
    pb = bytes.fromhex(payload)
    if evt == "0x3e" and sub in ("10", "1", "13") and len(pb) >= 6:
        status = pb[1]
        handle = struct.unpack("<H", pb[2:4])[0]
        ptype = pb[5] if len(pb) > 5 else None
        addr = pb[6:12].hex(":") if len(pb) >= 12 else "?"
        print(f"CONN t={ts:9.3f} {dirn} subevt=0x{int(sub):02x} status=0x{status:02x} handle=0x{handle:04x} addrtype={ptype} addr={addr}")
    if evt == "0x05":
        print(f"DISCONN t={ts:9.3f} {dirn} payload={payload}")
