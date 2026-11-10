#!/usr/bin/env python3
"""Dump raw bytes of pcapng EPBs with offsets, to nail the packet layout."""
import struct
from pathlib import Path

data = Path("research/captures/plume_app_sync_20261105.pcapng").read_bytes()
off = 0
t0 = None
idx = 0
n = 0
while off + 12 <= len(data) and n < 60:
    btype, blen = struct.unpack("<II", data[off:off + 8])
    if btype != 6:
        off += blen
        continue
    iface, tsh, tsl = struct.unpack("<III", data[off + 8:off + 20])
    caplen, origlen = struct.unpack("<II", data[off + 20:off + 28])
    pkt = data[off + 28:off + 28 + caplen]
    ts = (tsh << 32) | tsl
    if t0 is None:
        t0 = ts
    rel_ms = (ts - t0) / 1000.0
    print(f"#{n:03d} idx={idx} t+{rel_ms:8.0f}ms caplen={caplen} origlen={origlen} "
          f"pkt[0]={pkt[0]:02x} pkt[3]={pkt[3]:02x}")
    print(f"     {pkt.hex(' ')}")
    # try interpret as prefix(4)+HCI
    if len(pkt) >= 5:
        hci = pkt[4:]
        print(f"     HCI type=0x{hci[0]:02x} rest={hci[1:].hex(' ')}")
    idx += 1
    n += 1
    off += blen
