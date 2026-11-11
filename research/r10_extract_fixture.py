"""Reproduce tests/fixtures/history_r10_20261110_2044Z.hex from the R10 capture.

Parses research/captures/r10_btsnoop_hci_last_20261110_2044Z.log (the file
containing the real history download: 265 DATA notifications / 43,912 bytes)
and emits a tests/fixtures/*.hex file in the canonical fixture format:

  - comment/metadata lines (# ...)
  - ``# COMMAND WRITE: [ts] <hex>`` lines for every COMMAND write
  - ``--- NOTIFICATIONS ---`` then ``[ts] <size> <hex>`` per DATA notification
  - trailer counts

Timestamps are capture-relative seconds from capture start. No MAC addresses
or secret values are included (the connection predates the capture window, so
no address was recorded; AUTH values are per-session and not reproduced).

Research-only script; run once to (re)generate the committed fixture.
"""
import struct
from pathlib import Path

LAST = r'C:\Users\james\flow-bt\research\captures\r10_btsnoop_hci_last_20261110_2044Z.log'
OUT = Path('tests/fixtures/history_r10_20261110_2044Z.hex')

ATT_WRITE_REQ = 0x12
ATT_HANDLE_VALUE_NTF = 0x1B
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
def main() -> None:
    data = open(LAST, 'rb').read()
    recs, end = parse_std(data, 44)
    assert end == len(data), f'parse stopped at {end} of {len(data)}'
    ts0 = recs[0][0]

    cmd_writes = []   # (rel_s, value)
    data_ntfs = []    # (rel_s, value)
    for ts, flags, pkt in recs:
        if pkt[0] != 0x02:
            continue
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
            if wh == HANDLE_COMMAND:
                cmd_writes.append(((ts - ts0) / 1e6, body[2:]))
        elif op == ATT_HANDLE_VALUE_NTF:
            wh = struct.unpack_from('<H', body, 0)[0]
            if wh == HANDLE_DATA:
                data_ntfs.append(((ts - ts0) / 1e6, body[2:]))

    lines = [
        '# History download extracted from the R10 bugreport btsnoop capture',
        '# Source: research/captures/r10_btsnoop_hci_last_20261110_2044Z.log',
        '# (r10_bugreport_20261110_2044Z.zip, app session 2 history download)',
        '# Device address: not recorded - connection predates the capture window',
        '# No MAC addresses or secret values in this fixture.',
        '# Timestamps are capture-relative seconds from capture start.',
        '# Each DATA notification is the ATT value on handle 0x0028.',
        '# One notification per line: [timestamp] <size_decimal> <hex payload>',
        '',
        '# GATT SERVICES (relevant characteristics, handle numbers capture-local)',
        '  CHAR 30390101-4e55-4c10-9dce-b654f35fdf99 handle=37 properties=indicate,write svc=30390100-4e55-4c10-9dce-b654f35fdf99',
        '  CHAR 30390102-4e55-4c10-9dce-b654f35fdf99 handle=40 properties=notify svc=30390100-4e55-4c10-9dce-b654f35fdf99',
        '  CHAR 30390201-4e55-4c10-9dce-b654f35fdf99 handle=44 properties=write,read svc=30390200-4e55-4c10-9dce-b654f35fdf99',
        '',
        '# COMMAND writes to COMMAND 0x0025 (capture order; all complete)',
    ]
    for rel, val in cmd_writes:
        lines.append(f'# COMMAND WRITE: [{rel:+.6f}] {val.hex(" ")}')
    lines.append('')
    lines.append(f'# {len(cmd_writes)} COMMAND writes recorded')
    lines.append('')
    lines.append('--- NOTIFICATIONS ---')
    lines.append('')
    for rel, val in data_ntfs:
        lines.append(f'[{rel:+.6f}] {len(val)} {val.hex(" ")}')
    lines.append('')
    lines.append(f'# Total notifications captured: {len(data_ntfs)}')
    lines.append(f'# Total notification payload bytes: {sum(len(v) for _, v in data_ntfs)}')
    lines.append(f'# History window: +{data_ntfs[0][0]:.3f}s to +{data_ntfs[-1][0]:.3f}s')
    lines.append('# Download ended by: silence after final DATA chunk')
    lines.append('')

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'wrote {OUT}')
    print(f'COMMAND writes: {len(cmd_writes)}; DATA notifications: {len(data_ntfs)}; '
          f'bytes: {sum(len(v) for _, v in data_ntfs)}')


if __name__ == '__main__':
    main()
# END