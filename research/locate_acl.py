#!/usr/bin/env python3
"""Find which records contain the ACL handle bytes 02 42 00 / 02 41 00 and print context."""
import struct

data = open("research/captures/plume_app_full_20261109.btsnoop", "rb").read()

# Build record index
off = 12
recs = []
n = 0
while off + 24 <= len(data):
    orig, incl, flags, drops = struct.unpack(">IIII", data[off:off + 16])
    pdata = data[off + 24:off + 24 + incl]
    recs.append({"n": n, "off": off, "incl": incl, "dirbit": flags & 1,
                 "pstart": off + 24, "pend": off + 24 + incl, "pdata": pdata})
    off += 24 + incl
    n += 1

def rec_containing(file_off):
    for r in recs:
        if r["pstart"] <= file_off < r["pend"]:
            return r
    return None

print("Total records:", len(recs))
for label, pat in [("02 42 00 (ACL hdl 0x0042)", bytes.fromhex("024200")),
                   ("02 41 00 (ACL hdl 0x0041)", bytes.fromhex("024100")),
                   ("01 03 0c (HCI_Reset cmd)", bytes.fromhex("01030c"))]:
    idxs = [i for i in range(len(data) - 2) if data[i:i + 3] == pat]
    print(f"\n=== {label}: {len(idxs)} occurrences ===")
    shown = 0
    for i in idxs[:8]:
        r = rec_containing(i)
        if r is None:
            print(f"  file_off={i}: NOT inside any pdata (in header or gap)")
            continue
        rel = i - r["pstart"]
        print(f"  file_off={i} -> rec#{r['n']:05d} off={r['off']} incl={r['incl']} dirbit={r['dirbit']} rel_in_pdata={rel}")
        print(f"     pdata={r['pdata'].hex(' ')}")
        shown += 1
    if shown < len(idxs):
        print(f"  ... ({len(idxs)-shown} more not shown)")
