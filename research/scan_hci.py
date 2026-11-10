#!/usr/bin/env python3
"""Scan the btsnoop capture for HCI/ATT structure to reverse-engineer framing."""
import struct

data = open("research/captures/plume_app_full_20261109.btsnoop", "rb").read()
print("size", len(data))
for pat, name in [
    (bytes.fromhex("043e"), "evt LE_META 04 3e"),
    (bytes.fromhex("040e"), "evt CMD_COMPLETE 04 0e"),
    (bytes.fromhex("040f"), "evt CMD_STATUS 04 0f"),
    (bytes.fromhex("0103"), "CMD 01 03"),
    (bytes.fromhex("0242"), "ACL 02 42 00?"),
    (bytes.fromhex("0241"), "ACL 02 41 00?"),
]:
    idxs = [i for i in range(len(data) - 1) if data[i:i + 2] == pat]
    print(f"{name}: count={len(idxs)} first8={idxs[:8]}")

print("\n--- records whose pdata contains ATT WRITE_REQ 0x12 ---")
off = 12
n = 0
cnt = 0
while off + 24 <= len(data):
    orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
    pdata = data[off + 24:off + 24 + incl]
    if 0x12 in pdata:
        print(f"rec#{n:05d} off={off:6d} incl={incl:4d} dirbit={flags & 1} pdata={pdata.hex(' ')}")
        cnt += 1
    off += 24 + incl
    n += 1
print("total recs with 0x12:", cnt)
