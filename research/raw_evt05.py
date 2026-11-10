#!/usr/bin/env python3
"""Find HCI event 0x05 (Disconnection Complete) records and print handle+reason."""
import struct

data = open("research/captures/plume_app_full_20261109.btsnoop", "rb").read()
off = 12
n = 0
t0 = None
found = []
while off + 24 <= len(data):
    orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
    pdata = data[off + 24:off + 24 + incl]
    ts = struct.unpack(">I", pdata[:4])[0] if len(pdata) >= 4 else 0
    if t0 is None:
        t0 = ts
    t = (ts - t0) / 1e6
    if len(pdata) >= 5 and pdata[4] == 0x04 and len(pdata) >= 7:
        evt = pdata[5]
        elen = pdata[6]
        payload = pdata[7:7 + elen]
        if evt == 0x05:
            found.append((t, elen, payload.hex(' '), pdata.hex(' '), incl))
    off += 24 + incl
    n += 1

out = open("research/captures/evt05_out.txt", "w", encoding="utf-8")
ow = out.write
ow(f"t0={t0} evt05 count={len(found)}\n")
for t, elen, payload, raw, incl in found:
    handle = None
    reason = None
    if len(payload) >= 4:
        handle = struct.unpack("<H", payload[0:2])[0]
        reason = payload[2]
    handle_s = f"0x{handle:04x}" if handle is not None else "?"
    reason_s = f"0x{reason:02x}" if reason is not None else "?"
    ow(f"t={t:9.3f} elen={elen} incl={incl} handle={handle_s} reason={reason_s} payload={payload} raw={raw}\n")
out.close()
print("wrote research/captures/evt05_out.txt", len(found), "events")
