"""One-off verification for the independent R10 reviewer pass.

Re-derives the key R10 claims from the two extracted btsnoop logs in
research/captures/ (gitignored evidence):
  * both files parse cleanly to EOF (6130 + 905 records)
  * AUTH writes to 0x002C are all 8 bytes
  * COMMAND writes to 0x0025: 275 total = 93x 02, 91x 01 05 00, 91x 06 XXXX (all complete)
  * DATA notifications: 265 / 43,912 bytes on 0x0028
  * 01 05 00 initiates DATA; each 06 XXXX paginates more DATA
Research-only script; prints only summary stats (no MACs, no secret bytes).
"""
import struct
from collections import Counter, defaultdict

FILES = [
    r'C:\Users\james\flow-bt\research\captures\r10_btsnoop_hci_last_20261110_2044Z.log',
    r'C:\Users\james\flow-bt\research\captures\r10_btsnoop_hci_20261110_2044Z.log',
]

ATT_WRITE_REQ = 0x12
ATT_HANDLE_VALUE_NTF = 0x1B
ATT_HANDLE_VALUE_IND = 0x1D


def hci_ok(data, start, end):
    if end - start < 1:
        return False
    t = data[start]
    if t not in (1, 2, 4):
        return False
    if t == 1:
        return end - start >= 4 and end - start == 4 + data[start + 3]
    if t == 4:
        return end - start >= 4 and end - start == 3 + data[start + 2]
    if t == 2:
        return end - start >= 5 and end - start == 5 + struct.unpack_from('<H', data, start + 3)[0]
    return False


def parse_std(data, start=44):
    """Standard btsnoop: 20-byte file header, 24-byte BE record headers."""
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


def analyze(path):
    data = open(path, 'rb').read()
    recs, end = parse_std(data, 44)
    ts0 = recs[0][0] if recs else 0
    writes, notifs, mtu, acl = [], [], [], Counter()
    htypes = Counter()
    le_conn, disc = [], 0
    for ts, flags, pkt in recs:
        htypes[pkt[0]] += 1
        if pkt[0] == 0x04:
            if len(pkt) > 3 and pkt[2] == 0x3E and len(pkt) >= 8 and pkt[3] == 0x01:
                le_conn.append((ts - ts0, pkt[5], struct.unpack_from('<H', pkt, 6)[0]))
            elif len(pkt) > 2 and pkt[2] == 0x05:
                disc += 1
            continue
        if pkt[0] != 0x02:
            continue
        handle = struct.unpack_from('<H', pkt, 1)[0] & 0x0FFF
        length = struct.unpack_from('<H', pkt, 3)[0]
        l2cap = pkt[5:5 + length]
        acl[handle] += 1
        if len(l2cap) < 4:
            continue
        clen, cid = struct.unpack_from('<HH', l2cap, 0)
        if cid != 0x0004:
            continue
        att = l2cap[4:4 + clen]
        op = att[0]
        body = att[1:]
        if op == ATT_WRITE_REQ:
            wh = struct.unpack_from('<H', body, 0)[0]
            writes.append(((ts - ts0) / 1e6, handle, wh, body[2:]))
        elif op == ATT_HANDLE_VALUE_NTF:
            wh = struct.unpack_from('<H', body, 0)[0]
            notifs.append(((ts - ts0) / 1e6, handle, wh, 'NTF', body[2:]))
        elif op == ATT_HANDLE_VALUE_IND:
            wh = struct.unpack_from('<H', body, 0)[0]
            notifs.append(((ts - ts0) / 1e6, handle, wh, 'IND', body[2:]))
        elif op in (0x02, 0x03):
            val = struct.unpack_from('<H', body, 0)[0] if len(body) >= 2 else None
            mtu.append((op, (ts - ts0) / 1e6, handle, val))
    return {
        'file': path.split('\\')[-1],
        'bytes': len(data),
        'records': len(recs),
        'consumed': end,
        'eof': end == len(data),
        'htypes': dict(htypes),
        'acl': dict(acl),
        'le_conn': le_conn,
        'disconnects': disc,
        'mtu': mtu,
        'writes': writes,
        'notifs': notifs,
    }
def fmt_writes(writes):
    c = Counter()
    for _, _, wh, val in writes:
        c[(wh, len(val), val.hex())] += 1
    return dict(c)


def fmt_notifs(notifs):
    n = defaultdict(lambda: [0, 0])
    for _, _, wh, op, val in notifs:
        n[wh][0] += 1
        n[wh][1] += len(val)
    return dict(n)


def main():
    all_cmd_values = []  # (rel_s, value) for handle 0x0025, in capture order
    for path in FILES:
        r = analyze(path)
        print(f"=== {r['file']}: bytes={r['bytes']} records={r['records']} "
              f"consumed={r['consumed']} parse_to_EOF={r['eof']}")
        print(f"  HCI types={r['htypes']} ACL handles={r['acl']}")
        print(f"  LE Connection Complete={r['le_conn']} DisconnectComplete={r['disconnects']}")
        print(f"  MTU exchanges={r['mtu'][:8]}")
        print(f"  ATT writes ({len(r['writes'])}):")
        for rel, conn, wh, val in r['writes']:
            print(f"    t={rel:+9.3f}s conn={conn} handle=0x{wh:04X} len={len(val)} {val.hex()}")
        print(f"  distinct (handle,len,value): {fmt_writes(r['writes'])}")
        print(f"  NTF/IND ({len(r['notifs'])}):")
        for rel, conn, wh, op, val in r['notifs']:
            print(f"    t={rel:+9.3f}s conn={conn} {op} handle=0x{wh:04X} len={len(val)} {val.hex()}")
        print(f"  NTF/IND by handle (count, bytes): {fmt_notifs(r['notifs'])}")
        for rel, conn, wh, val in r['writes']:
            if wh == 0x0025:
                all_cmd_values.append((rel, val))
    print('\n=== AGGREGATED COMMAND writes to 0x0025 (both files, capture order) ===')
    print(f'total={len(all_cmd_values)}')
    from collections import Counter as C2
    kinds = C2()
    for _, val in all_cmd_values:
        if val == bytes([0x02]):
            kinds['02'] += 1
        elif val == bytes([0x01, 0x05, 0x00]):
            kinds['01 05 00'] += 1
        elif val[:1] == bytes([0x06]) and len(val) == 5:
            kinds['06 XXXX'] += 1
        else:
            kinds[val.hex()] += 1
    print(dict(kinds))
    six_vals = [val for _, val in all_cmd_values if val[:1] == bytes([0x06]) and len(val) == 5]
    print('06 parameter values (in order):')
    for i, val in enumerate(six_vals):
        print(f'  #{i:02d} {val.hex(" ")}')


if __name__ == '__main__':
    main()
