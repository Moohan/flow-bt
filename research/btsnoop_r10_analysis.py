"""Analyze the r10 bugreport btsnoop capture (Researcher task R10).

Parses research/captures/r10_btsnoop_hci_last_20261110_2044Z.log (standard
btsnoop: 20-byte file header, 24-byte BE record headers orig/incl/flags/drops/
ts8, then incl bytes of HCI data starting with an HCI type byte) and the
smaller r10_btsnoop_hci_20261110_2044Z.log best-effort.

Decodes HCI ACL -> L2CAP -> ATT and reports:
  * connection handles / addresses (LE Connection Complete)
  * every ATT write to the AUTH / COMMAND handles (byte counts -> truncation
    check: do AUTH writes carry all 8 bytes, are COMMAND writes complete?)
  * every ATT notification/indication (DATA chunks?) and what command preceded
    them
  * verdict: does the window contain a real GATT connection + history download,
    or only scanning?
"""
import struct
from collections import Counter, defaultdict

LAST = r'C:\Users\james\flow-bt\research\captures\r10_btsnoop_hci_last_20261110_2044Z.log'
SMALL = r'C:\Users\james\flow-bt\research\captures\r10_btsnoop_hci_20261110_2044Z.log'

# ATT opcodes
ATT_WRITE_REQ = 0x12
ATT_WRITE_RSP = 0x13
ATT_HANDLE_VALUE_NTF = 0x1B
ATT_HANDLE_VALUE_IND = 0x1D
ATT_MTU_REQ = 0x02
ATT_MTU_RSP = 0x03


def hci_ok(data, start, end):
    if end - start < 1:
        return False
    t = data[start]
    if t not in (1, 2, 4):
        return False
    if t == 1:
        if end - start < 4:
            return False
        return end - start == 4 + data[start + 3]
    if t == 4:
        if end - start < 4:
            return False
        return end - start == 3 + data[start + 2]
    if t == 2:
        if end - start < 5:
            return False
        return end - start == 5 + struct.unpack_from('<H', data, start + 3)[0]
    return False


def parse_std(data, start=44):
    """Standard btsnoop: walk 24-byte BE records from `start`."""
    pos = start
    recs = []
    while pos + 24 <= len(data):
        orig, incl, flags, drops = struct.unpack_from('>IIII', data, pos)
        ts = struct.unpack_from('>Q', data, pos + 16)[0]
        dstart = pos + 24
        dend = dstart + incl
        if incl > 4000 or dend > len(data):
            break
        if not hci_ok(data, dstart, dend):
            break
        recs.append((ts, flags, data[dstart:dend]))
        pos = dend
    return recs, pos


def decode_acl(pkt):
    handle_flags = struct.unpack_from('<H', pkt, 1)[0]
    handle = handle_flags & 0x0FFF
    pb = (handle_flags >> 12) & 0x03
    length = struct.unpack_from('<H', pkt, 3)[0]
    l2cap = pkt[5:5 + length]
    return handle, pb, length, l2cap


def decode_l2cap(pdu):
    if len(pdu) < 4:
        return None
    length, cid = struct.unpack_from('<HH', pdu, 0)
    return cid, pdu[4:4 + length]


def main():
    data = open(LAST, 'rb').read()
    recs, end = parse_std(data, 44)
    print('LAST file: bytes', len(data), 'parsed records:', len(recs),
          'consumed to offset', end, 'of', len(data))
    ts0 = recs[0][0] if recs else 0

    writes = []      # (ts_rel, conn_handle, att_handle, value, pb)
    notifications = []  # (ts_rel, conn_handle, att_handle, opname, value)
    mtu_exchanges = []
    other_att = Counter()
    hci_types = Counter()
    le_con_complete = []
    acl_handles = Counter()

    for ts, flags, pkt in recs:
        hci_types[pkt[0]] += 1
        rel = ts - ts0
        if pkt[0] == 0x04:  # HCI Event
            if len(pkt) > 3 and pkt[2] == 0x3E and len(pkt) >= 8:  # LE meta
                if pkt[3] == 0x01:  # LE Connection Complete
                    status = pkt[5] if len(pkt) > 5 else None
                    handle = struct.unpack_from('<H', pkt, 6)[0] if len(pkt) > 8 else None
                    addr_type = pkt[8] if len(pkt) > 8 else None
                    addr = pkt[9:15][::-1].hex() if len(pkt) >= 15 else None
                    le_con_complete.append((rel, status, handle, addr_type, addr))
            continue
        if pkt[0] != 0x02:
            continue
        handle, pb, length, l2cap = decode_acl(pkt)
        acl_handles[handle] += 1
        decoded = decode_l2cap(l2cap)
        if not decoded:
            continue
        cid, att_pdu = decoded
        if cid != 0x0004:
            continue
        opcode = att_pdu[0]
        body = att_pdu[1:]
        if opcode == ATT_WRITE_REQ:
            wh = struct.unpack_from('<H', body, 0)[0]
            writes.append((rel, handle, wh, body[2:], pb))
        elif opcode == ATT_WRITE_RSP:
            pass
        elif opcode == ATT_HANDLE_VALUE_NTF:
            wh = struct.unpack_from('<H', body, 0)[0]
            notifications.append((rel, handle, wh, 'NTF', body[2:]))
        elif opcode == ATT_HANDLE_VALUE_IND:
            wh = struct.unpack_from('<H', body, 0)[0]
            notifications.append((rel, handle, wh, 'IND', body[2:]))
        elif opcode in (ATT_MTU_REQ, ATT_MTU_RSP):
            val = struct.unpack_from('<H', body, 0)[0] if len(body) >= 2 else None
            mtu_exchanges.append((opcode, rel, handle, val))
        else:
            other_att[opcode] += 1

    print('\nHCI packet type counts:', dict(hci_types))
    print('ACL handle counts:', dict(acl_handles))
    print('LE Connection Complete events:')
    for e in le_con_complete:
        print('   ', e)
    print('\nMTU exchanges:', mtu_exchanges[:10])
    print('\nATT writes (phone->device):', len(writes))
    for rel, conn, wh, value, pb in writes:
        print('   t=%+9.3fs conn=%d handle=0x%04X len=%d pb=%d  %s' % (
            rel / 1e6, conn, wh, len(value), pb, value.hex()))
    print('\nNotifications/indications (device->phone):', len(notifications))
    for rel, conn, wh, op, value in notifications:
        print('   t=%+9.3fs conn=%d %s handle=0x%04X len=%d  %s' % (
            rel / 1e6, conn, op, wh, len(value), value.hex()))
    print('\nOther ATT opcodes:', dict(other_att))
    print('\nATT write responses:', sum(1 for _ in recs))


if __name__ == '__main__':
    main()
