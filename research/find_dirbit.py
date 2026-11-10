#!/usr/bin/env python3
"""Determine the btsnoop direction bit by correlating flags bits with HCI/ATT direction.

Ground truth for direction:
  HCI CMD (0x01)  = host->controller (phone->device)
  HCI EVT (0x04)  = controller->host (device->phone)
  HCI ACL (0x02)  = direction from ATT opcode semantics:
                    client opcodes (Write Req, Read Req, MTU Req, Confirmation, ...) -> phone->device
                    server opcodes (Notification, Indication, Write Rsp, ...) -> device->phone
"""
import struct

data = open("research/captures/plume_app_full_20261109.btsnoop", "rb").read()

ATT_CLIENT = {0x02, 0x04, 0x06, 0x08, 0x0a, 0x0c, 0x0e, 0x10, 0x12, 0x14, 0x1e, 0x1f}
ATT_SERVER = {0x01, 0x03, 0x05, 0x07, 0x09, 0x0b, 0x0d, 0x0f, 0x11, 0x13, 0x1b, 0x1d}

# counts per bit: how many records have bit set, among TX vs RX
tx_set = [0] * 32  # bit set and direction TX
rx_set = [0] * 32  # bit set and direction RX
tx_n = 0
rx_n = 0

off = 12
while off + 24 <= len(data):
    orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
    pdata = data[off + 24:off + 24 + incl]
    direction = None
    if len(pdata) >= 5:
        t = pdata[4]
        if t == 0x01:
            direction = "TX"  # HCI command
        elif t == 0x04:
            direction = "RX"  # HCI event
        elif t == 0x02 and len(pdata) >= 9:
            plen = struct.unpack("<H", pdata[7:9])[0]
            l2cap = pdata[9:9 + plen]
            if len(l2cap) >= 4:
                cid = struct.unpack("<H", l2cap[2:4])[0]
                att = l2cap[4:]
                if cid in (0x0004, 0x0005) and len(att) >= 1:
                    op = att[0]
                    if op in ATT_CLIENT:
                        direction = "TX"
                    elif op in ATT_SERVER:
                        direction = "RX"
    if direction is None:
        off += 24 + incl
        continue
    if direction == "TX":
        tx_n += 1
    else:
        rx_n += 1
    for b in range(32):
        if (flags >> b) & 1:
            if direction == "TX":
                tx_set[b] += 1
            else:
                rx_set[b] += 1
    off += 24 + incl

print(f"TX records={tx_n} RX records={rx_n}")
print("bit | tx_set | rx_set | interpretation")
for b in range(8):
    print(f"  {b} | {tx_set[b]:6d} | {rx_set[b]:6d} | "
          f"{'TX=1,RX=0' if tx_set[b]==tx_n and rx_set[b]==0 else ('TX=0,RX=1' if tx_set[b]==0 and rx_set[b]==rx_n else 'MIXED')}")
