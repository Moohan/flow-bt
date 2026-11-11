import sys
sys.path.insert(0, r'C:\Users\james\flow-bt\research')
import struct
from collections import defaultdict
from btsnoop_r10_analysis import parse_std, decode_acl, decode_l2cap

LAST = r'C:\Users\james\flow-bt\research\captures\r10_btsnoop_hci_last_20261110_2044Z.log'
OUT = r'C:\Users\james\flow-bt\research\captures\r10_event_timeline.txt'

data = open(LAST, 'rb').read()
recs, _ = parse_std(data, 44)
ts0 = recs[0][0]

events = []          # (rel_s, kind, text)
data_totals = defaultdict(int)
data_count = 0
first_data_ts = None
auth_writes = []
cmd_writes = []

for ts, flags, pkt in recs:
    r = (ts - ts0) / 1e6
    if pkt[0] == 0x04:  # HCI Event
        if len(pkt) > 3 and pkt[2] == 0x3E:  # LE meta
            sub = pkt[3]
            if sub == 0x01:
                h = struct.unpack_from('<H', pkt, 6)[0]
                events.append((r, 'CONN', 'handle=%d addr_type=%d addr=%s' % (
                    h, pkt[8], pkt[9:15][::-1].hex())))
            elif sub == 0x02:
                events.append((r, 'SCAN', 'LE advertising report'))
            elif sub == 0x05:
                events.append((r, 'ADV_TERM', 'advertising set terminated'))
            elif sub == 0x03:
                events.append((r, 'CONN_UPDATE', ''))
        elif len(pkt) > 2 and pkt[2] == 0x05:  # Disconnect Complete
            events.append((r, 'DISCONNECT', 'status=%d' % pkt[3]))
        continue
    if pkt[0] != 0x02:
        continue
    h, pb, length, l2cap = decode_acl(pkt)
    decoded = decode_l2cap(l2cap)
    if not decoded:
        continue
    cid, att_pdu = decoded
    if cid != 0x0004:
        continue
    op = att_pdu[0]
    body = att_pdu[1:]
    if op == 0x12:  # Write Req
        wh = struct.unpack_from('<H', body, 0)[0]
        val = body[2:]
        tag = ''
        if wh == 0x002C:
            tag = ' AUTH'
            auth_writes.append((r, val.hex()))
        elif wh == 0x0025:
            tag = ' COMMAND'
            cmd_writes.append((r, val.hex()))
        events.append((r, 'WRITE', 'conn=%d handle=0x%04X len=%d%s  %s' % (h, wh, len(val), tag, val.hex())))
    elif op == 0x1B:  # Notification
        wh = struct.unpack_from('<H', body, 0)[0]
        val = body[2:]
        data_totals[wh] += len(val)
        data_count += 1
        if first_data_ts is None:
            first_data_ts = r
        events.append((r, 'NTF', 'conn=%d handle=0x%04X len=%d' % (h, wh, len(val))))
    elif op == 0x1D:  # Indication
        wh = struct.unpack_from('<H', body, 0)[0]
        val = body[2:]
        events.append((r, 'IND', 'conn=%d handle=0x%04X len=%d  %s' % (h, wh, len(val), val.hex())))

with open(OUT, 'w') as f:
    f.write('LAST file records parsed: %d\n' % len(recs))
    f.write('ts0=%d\n\n' % ts0)
    for r, kind, text in events:
        f.write('t=%+9.3fs %s %s\n' % (r, kind, text))
    f.write('\nDATA notifications total: %d bytes per handle: %s\n' % (data_count, dict(data_totals)))
    f.write('first DATA at t=%.3f\n' % first_data_ts if first_data_ts is not None else 'no DATA\n')
    f.write('\nAUTH writes (handle 0x002C):\n')
    for r, val in auth_writes:
        f.write('  t=%+9.3fs %s (len=%d)\n' % (r, val, len(val)//2))
    f.write('\nCOMMAND writes (handle 0x0025):\n')
    for r, val in cmd_writes:
        f.write('  t=%+9.3fs %s (len=%d)\n' % (r, val, len(val)//2))

print('wrote', OUT, 'events:', len(events))
print('AUTH writes:', len(auth_writes), 'COMMAND writes:', len(cmd_writes))
print('DATA notifications:', data_count, dict(data_totals), 'first DATA t=%.3f' % first_data_ts if first_data_ts else 'none')
