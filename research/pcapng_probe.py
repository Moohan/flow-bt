#!/usr/bin/env python3
"""Probe the pcapng capture structure: list block types, link type, first packets."""
import struct
from collections import Counter
from pathlib import Path

data = Path("research/captures/plume_app_sync_20261105.pcapng").read_bytes()
print("size", len(data))
print("magic", data[:4].hex(" "))

off = 0
blocks = []
while off + 12 <= len(data):
    btype, blen = struct.unpack("<II", data[off:off + 8])
    blocks.append((off, btype, blen))
    off += blen
print("num blocks", len(blocks))
print("type counts:", dict(Counter(b[1] for b in blocks)))

# Interface Description Block at off=28 (type 1, len 20): link type at offset +12..+14
ifd = blocks[1]
link_type = struct.unpack("<H", data[ifd[0] + 12:ifd[0] + 14])[0]
print("link type:", link_type, "(1=user0=raw IP? 101=Linux SLL, 253=?)")

# Dump first few EPB packets
count = 0
for off, btype, blen in blocks:
    if btype != 6:
        continue
    # EPB: interface(4) ts_high(4) ts_low(4) caplen(4) origlen(4) then packet data
    iface = struct.unpack("<I", data[off + 8:off + 12])[0]
    tsh = struct.unpack("<I", data[off + 12:off + 16])[0]
    tsl = struct.unpack("<I", data[off + 16:off + 20])[0]
    caplen = struct.unpack("<I", data[off + 20:off + 24])[0]
    origlen = struct.unpack("<I", data[off + 24:off + 28])[0]
    pkt = data[off + 28:off + 28 + caplen]
    ts = (tsh << 32) | tsl
    print(f"\nEPB off={off} iface={iface} ts={ts} caplen={caplen} origlen={origlen}")
    print("  ", pkt[:40].hex(" "))
    count += 1
    if count >= 8:
        break
