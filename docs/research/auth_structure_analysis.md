# Research — Auth structure analysis: two recovered 4-byte partial AUTH values

**Role:** Coder (analysis only; no hardware interaction). **Status:** complete.
**Source:** `research/captures/auth_reassembly.log` (gitignored), derived from
`research/captures/plume_app_full_20261109.btsnoop` records #01903 and #02742.
**Rule:** Report byte-level observations only; no speculation beyond the bytes.

## 1. Inputs

| Source | Value (hex) | Bytes captured | Bytes missing |
|--------|-------------|----------------|---------------|
| Static AUTH_KEY (`src/flow_bt/constants.py`) | a5 97 14 69 30 b0 13 03 | 8/8 | 0 |
| Session 1 AUTH write (record #01903, t=1634.867s) | 3f c2 f1 6a ?? ?? ?? ?? | 4/8 | 4 |
| Session 2 AUTH write (record #02742, t=1831.872s) | 05 c3 f1 6a ?? ?? ?? ?? | 4/8 | 4 |

Both AUTH writes are ATT Write Reqs to the AUTH value handle (0x002C in that capture).
Each Write Req L2CAP PDU carries length field 11 = opcode(1) + handle(2) + 8-byte value,
so the full 8-byte value fits in one unfragmented L2CAP frame. The btsnoop recorder
truncated each AUTH record: HCI data-length says 15 bytes of L2CAP data but only 11
L2CAP bytes were captured, so the last 4 value bytes are absent. No continuation
fragment carrying the missing bytes exists on connection 0x0042.

## 2. Byte-level comparison

### 2.1 Session 1 vs Session 2 (the two partial values)

| Offset | Session 1 | Session 2 | Same? |
|--------|-----------|-----------|-------|
| 0 | 3f | 05 | No |
| 1 | c2 | c3 | No (differs by 0x01) |
| 2 | f1 | f1 | **Yes** |
| 3 | 6a | 6a | **Yes** |
| 4-7 | ?? ?? ?? ?? | ?? ?? ?? ?? | Unknown (truncated) |

**Observed:**
- Bytes at offsets 2–3 are identical (`f1 6a`) across both sessions.
- Bytes at offsets 0–1 differ: `3f c2` vs `05 c3` (offset 1 differs by exactly 1).
- Offset 0 differs by `3a` (0x3f − 0x05 = 0x3a).

### 2.2 Partial values vs static AUTH_KEY

| Offset | Partial S1 | Partial S2 | Static AUTH_KEY | Match S1? | Match S2? |
|--------|------------|------------|-----------------|-----------|-----------|
| 0 | 3f | 05 | a5 | No | No |
| 1 | c2 | c3 | 97 | No | No |
| 2 | f1 | f1 | 14 | No | No |
| 3 | 6a | 6a | 69 | No | No |
| 4-7 | ?? ?? ?? ?? | ?? ?? ?? ?? | 30 b0 13 03 | Unknown | Unknown |

**Observed:**
- No contiguous bytes of either partial AUTH value match any contiguous bytes of the
  static AUTH_KEY at the same offset.
- Neither partial value equals the static AUTH_KEY or any substring of it.

### 2.3 L2CAP record header check (truncation vs parser bug)

Per `auth_reassembly.log`:

- Record #01903: `truncated=True`, `l2cap_len_field=11`, `value_len=4/8`, `missing=4`
  - ATT bytes captured: `12 00 2c 3f c2 f1 6a` (opcode 0x12 = Write Req, handle 0x002c, 4 value bytes)
  - The L2CAP length field (11) indicates an 11-byte ATT payload: opcode(1) + handle(2) + value(8) = 11.
  - Only 4 of the 8 value bytes were captured by the recorder.
- Record #02742: `truncated=True`, `l2cap_len_field=11`, `value_len=4/8`, `missing=4`
  - ATT bytes captured: `12 00 2c 05 c3 f1 6a`
  - Same truncation pattern: 4 of 8 value bytes captured.

**Verdict on truncation cause:** The L2CAP length field confirms the full 11-byte ATT payload
(opcode + handle + 8-byte value) was sent as a single unfragmented frame. The btsnoop recorder
captured only 11 L2CAP bytes (of 15 indicated by the HCI data-length field), so the last 4
value bytes are absent from the capture file. This is a **recorder truncation**, not a parser
bug — no separate continuation fragment carries the missing bytes, and fragment reassembly
cannot recover them.

## 3. Summary of findings

1. The two per-session AUTH values share bytes `f1 6a` at offsets 2–3.
2. The two values differ at offsets 0–1 (`3f c2` vs `05 c3`).
3. Neither partial value matches any contiguous bytes of the static AUTH_KEY.
4. The static AUTH_KEY does not appear anywhere in the capture (count = 0).
5. The full 8-byte per-session AUTH value is NOT recoverable from this capture — recorder
   truncation removed exactly 4 bytes from each of the two AUTH Write Req records.
6. The truncation is a recorder limitation (HCI data-length > captured bytes), not a parser
   bug; L2CAP fragment reassembly does not recover the missing bytes.

## 4. Files

- `research/captures/auth_reassembly.log` — full reassembly log (gitignored, not committed)
- `docs/research/capture-analysis-2.md` — capture context, record indices #01903/#02742
- No MACs or full auth values in committed files.