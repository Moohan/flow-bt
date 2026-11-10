#!/usr/bin/env python3
"""Print raw pdata for specific record indices."""
import struct

data = open("research/captures/plume_app_full_20261109.btsnoop", "rb").read()
want = {1903, 1969, 2085, 2095, 2742, 1510}
off = 12
n = 0
while off + 24 <= len(data):
    if n in want:
        orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
        pdata = data[off + 24:off + 24 + incl]
        print(f"#{n:05d} off={off:6d} incl={incl:4d} dirbit={flags & 1} orig={orig}")
        print(f"    pdata={pdata.hex(' ')}")
        # ACL parse if type byte at pdata[4]
        if len(pdata) >= 5 and pdata[4] == 0x02 and len(pdata) >= 9:
            hle = struct.unpack("<H", pdata[5:7])[0]
            acl_handle = hle & 0x0FFF
            plen = struct.unpack("<H", pdata[7:9])[0]
            l2cap = pdata[9:9 + plen]
            print(f"    ACL handle=0x{acl_handle:04x} plen={plen} l2cap={l2cap.hex(' ')}")
            if len(l2cap) >= 4:
                cid = struct.unpack("<H", l2cap[2:4])[0]
                att = l2cap[4:]
                print(f"    CID=0x{cid:04x} ATT={att.hex(' ')}")
                if len(att) >= 3:
                    ah = struct.unpack("<H", att[0:2])[0]
                    print(f"    ATT handle=0x{ah:04x} value={att[2:].hex(' ')}")
    else:
        orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
    off += 24 + incl
    n += 1
