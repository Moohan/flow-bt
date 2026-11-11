"""Stage 2 analysis for the R10 capture (Researcher).

From `research/captures/r10_btsnoop_hci_last_20261110_2044Z.log` (the file
containing the full history download):
  a. Dump every 5-byte `06 XX XX XX XX` COMMAND write (91 values) in capture
     order and test the 4-byte parameter pattern: monotonic? fixed deltas?
     correlated with DATA byte offsets, notification counts, timestamps, or
     the `05 <LE-uint32>` countdown values?
  b. Correlate the `05 <LE-uint32>` COMMAND indications (observed max 717,
     min 13) against bytes/records delivered at each indication to pin down
     semantics (records remaining? bytes remaining? end-of-download signal).

Writes a full dump to research/captures/r10_stage2_dump.txt (gitignored
evidence) and prints summaries. No MACs or secret bytes are printed.
"""
import struct
from collections import Counter, defaultdict

LAST = r'C:\Users\james\flow-bt\research\captures\r10_btsnoop_hci_last_20261110_2044Z.log'
OUT = r'C:\Users\james\flow-bt\research\captures\r10_stage2_dump.txt'

ATT_WRITE_REQ = 0x12
ATT_HANDLE_VALUE_NTF = 0x1B
ATT_HANDLE_VALUE_IND = 0x1D
HANDLE_AUTH = 0x002C
HANDLE_COMMAND = 0x0025
HANDLE_DATA = 0x0028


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
def main():
    data = open(LAST, 'rb').read()
    recs, end = parse_std(data, 44)
    ts0 = recs[0][0]
    lines = []
    writes = []   # (rel_s, handle, value)
    data_ntfs = []  # (rel_s, length)
    cmd_inds = []   # (rel_s, value hex)

    for ts, flags, pkt in recs:
        rel = (ts - ts0) / 1e6
        if pkt[0] == 0x02:
            handle = struct.unpack_from('<H', pkt, 1)[0] & 0x0FFF
            length = struct.unpack_from('<H', pkt, 3)[0]
            l2cap = pkt[5:5 + length]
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
                writes.append((rel, wh, body[2:]))
            elif op == ATT_HANDLE_VALUE_NTF:
                wh = struct.unpack_from('<H', body, 0)[0]
                if wh == HANDLE_DATA:
                    data_ntfs.append((rel, len(body[2:])))
            elif op == ATT_HANDLE_VALUE_IND:
                wh = struct.unpack_from('<H', body, 0)[0]
                if wh == HANDLE_COMMAND:
                    cmd_inds.append((rel, body[2:]))
    lines.append(f'records parsed: {len(recs)} (to EOF: {end == len(data)})')
    lines.append('')
    lines.append('--- ALL COMMAND writes to 0x0025 (capture order) ---')
    cmd_writes = [(r, v) for r, wh, v in writes if wh == HANDLE_COMMAND]
    lines.append(f'count={len(cmd_writes)}')
    for i, (rel, val) in enumerate(cmd_writes):
        lines.append(f'#{i:03d} t={rel:+9.3f}s len={len(val)} {val.hex(" ")}')
    lines.append('')
    lines.append('--- ALL 5-byte 06 pagination writes (capture order) ---')
    six_writes = [(r, v) for r, v in cmd_writes if v[:1] == b'\x06' and len(v) == 5]
    lines.append(f'count={len(six_writes)}')
    params = [int.from_bytes(v[1:], 'little') for _, v in six_writes]
    params_be = [int.from_bytes(v[1:], 'big') for _, v in six_writes]
    lines.append('param LE uint32 values (in order): ' + ', '.join(str(p) for p in params))
    lines.append('param BE uint32 values (in order): ' + ', '.join(str(p) for p in params_be))
    deltas = [params[i + 1] - params[i] for i in range(len(params) - 1)]
    lines.append('LE deltas between consecutive params: min=%d max=%d top=%s' % (
        min(deltas), max(deltas), Counter(deltas).most_common(10)))
    mono = all(params[i + 1] >= params[i] for i in range(len(params) - 1))
    lines.append('monotonic non-decreasing (LE): %s' % mono)
    lines.append('all 4-byte params distinct: %s' % (len(set(params)) == len(params)))
    first_ts = six_writes[0][0]
    last_ts = six_writes[-1][0]
    lines.append('first 06 at t=%+.3fs, last 06 at t=%+.3fs, span=%.3fs' % (
        first_ts, last_ts, last_ts - first_ts))
    lines.append('')
    lines.append('--- DATA notifications on 0x0028 (capture order) ---')
    lines.append(f'count={len(data_ntfs)} total_bytes={sum(l for _, l in data_ntfs)}')
    cum_b = 0
    cum_n = 0
    for i, (rel, ln) in enumerate(data_ntfs):
        cum_b += ln
        cum_n += 1
        if i % 25 == 0 or i == len(data_ntfs) - 1:
            lines.append(f'#{i:03d} t={rel:+9.3f}s len={ln} cum_bytes={cum_b} cum_count={cum_n}')

    lines.append('')
    lines.append('--- 05 <LE-uint32> COMMAND indications with delivery state ---')
    five_inds = [(rel, v) for rel, v in cmd_inds if v[:1] == b'\x05']
    lines.append(f'count={len(five_inds)}')
    data_sorted = sorted(data_ntfs)

    def delivery_at(t):
        b = 0
        n = 0
        for rel2, ln in data_sorted:
            if rel2 <= t + 1e-6:
                b += ln
                n += 1
            else:
                break
        return b, n

    total_bytes = sum(l for _, l in data_ntfs)
    total_count = len(data_ntfs)
    for i, (rel, val) in enumerate(five_inds):
        v = int.from_bytes(val[1:], 'little') if len(val) >= 5 else None
        b, n = delivery_at(rel)
        lines.append(f'#{i:03d} t={rel:+9.3f}s val={val.hex(" ")} LE_u32={v} '
                     f'bytes_delivered={b} count_delivered={n} '
                     f'bytes_remaining={total_bytes - b} count_remaining={total_count - n}')

    lines.append('')
    lines.append('--- alignment: each 06 write vs next DATA burst ---')
    for i, (rel, val) in enumerate(six_writes):
        nxt = None
        for rel2, ln in data_sorted:
            if rel2 > rel + 0.001:
                nxt = (rel2, ln)
                break
        if nxt is None:
            nxt_s = 'none'
            nxt_len = 0
        else:
            nxt_s = '%+.3fs' % nxt[0]
            nxt_len = nxt[1]
        lines.append('06#%02d t=%+.3f %s -> next DATA t=%s len=%d' % (
            i, rel, val[1:].hex(' '), nxt_s, nxt_len))

    open(OUT, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print('wrote', OUT, '(%d lines)' % len(lines))
    print('06 count:', len(six_writes))
    print('LE params distinct:', len(set(params)), 'of', len(params), '| monotonic:', mono)
    print('05 indications:', len(five_inds))
    print('DATA:', total_count, 'ntfs,', total_bytes, 'bytes')


if __name__ == '__main__':
    main()