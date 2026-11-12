# Research R4 — Flow 2 history record layout

**Status:** done (reviewer signed off; open questions U1–U7 remain documented)  
**Role:** Researcher  
**Purpose:** Reverse-engineer the layout of the history records carried in the DATA notifications (handle 0x0028) captured from the official Plume app. All claims below are derived from the two app captures; no live hardware interaction was performed in this task. No MAC addresses or secret values appear in this document or in the fixtures.

## Inputs (files on disk)

| Capture | Role | Extracted DATA notifications |
|---|---|---|
| `research/captures/plume_app_sync_20261105.pcapng` (Nov 5 app sync) | pcapng, recorder-truncated | 63 DATA notifications found, **all truncated** (snapshot length caplen=19 bytes, wire length 29–256 bytes). **Zero complete notifications.** |
| `research/captures/plume_app_full_20261109.btsnoop` (Nov 9, two app sessions) | btsnoop HCI snoop | 29 DATA notifications, **all complete**: session 1 = 22 (t=1635.5–1680.7 s), session 2 = 7 (t=1853.6–1919.3 s). Total captured payload = 3488 bytes. |

Fixtures (one notification per line, `[timestamp] <size> <hex>`, no MAC):
- `tests/fixtures/history_appcapture_20261105.hex` — 0 notifications (all truncated; recorded for completeness).
- `tests/fixtures/history_appcapture_20261109.hex` — 29 complete notifications, 3488 bytes.

Extraction script: `research/extract_history_notifications.py` (reproducible; parses both capture formats). The btsnoop `orig_len` field is unreliable in this capture (garbage values such as 262163), so completeness for btsnoop is judged from the ATT PDU itself: every DATA notification parses as a clean ATT NOTIFICATION (op 0x1b) on handle 0x0028, and both sessions end on clean record boundaries. `capture-analysis-2.md` (§7) treats these as complete MTU chunks to be reassembled.
## Method

The btsnoop capture was decoded per `capture-analysis-2.md` §2: record header
`[orig_len(4)][incl_len(4)][flags(4)][drops(4)][ts(8)]` (BE) + `pdata[incl_len]`,
`pdata` = `[4-byte relative-ts prefix][HCI packet]`. HCI ACL (type 0x02) → L2CAP
(CID 0x0004/0x0005) → ATT PDU. DATA notifications = ATT NOTIFICATION (0x1b)
on handle 0x0028, device→phone. Notification values (ATT payload, i.e. bytes
after the 3-byte ATT op+handle header) were concatenated per session in
capture order and scanned for 4-byte little-endian timestamp-like fields
(pattern `?? ?? f1 6a` / `c1 f1 6a` / `c3 f1 6a`, i.e. Unix-epoch seconds in
the 0x6af1xxxx range).

## 1. Measured facts (HIGH confidence)

### F1 — Record stream exists and is chunked across notifications
- 29 DATA notifications total: 22 in session 1 (capture-relative t=1635.5–1680.7 s) and 7 in session 2 (t=1853.6–1919.3 s), matching `capture-analysis-2.md` §8 frame index (first history notification 1635.519 s, last session-1 1680.747 s, last session-2 1919.346 s).
- Notification payloads (ATT values) range from 9 to 236 bytes; session-1 stream = 3052 bytes, session-2 stream = 436 bytes.
- Multiple records are packed into a single notification (chunked); `capture-analysis-2.md` §7.2 describes this as "reassemble MTU chunks."

### F2 — Records embed a 4-byte little-endian timestamp
- 159 timestamp fields found in the session-1 stream, 20 in session-2.
- Every timestamp is a LE uint32 in the range `0x6af1baef`–`0x6af1c323` (Unix-epoch seconds, November 2026 — consistent with the 2026-11-09 capture).
- The `f1 6a` high half is constant; the low two bytes vary with time of day, confirming a wall-clock timestamp rather than a counter.
- **Evidence:** session-1 first record `ef ba f1 6a` (= 0x6af1baef), session-2 last record `23 c3 f1 6a` (= 0x6af1c323).

### F3 — Multiple record types share one timestamp (a "reading set")
- Consecutive records frequently carry identical timestamps, e.g. session 1 ts `0x6af1bbde` appears with types 0x08 (v=100.0), 0x01 (v=5.2908), 0x02 (v=224.0), 0x07 (v=12355.0), 0x0d (v=1.0) — five different record types at one instant.
- **Interpretation:** each timestamped instant emits several typed sensor readings; the record type byte identifies the channel/kind.

### F4 — The value field is usually a little-endian float32
- The 4 bytes after each timestamp decode as plausible float32 sensor readings: 2.0, 3.0, 47.7, 100.0, 5.2908, 224.0, 1.0, 11.15, 116.4, 4.3470, 219.0, 2.0559, 13.13, 215.0.
- Exception: type 0x07 yields large values (12355.0, 12372.5) that look more like a raw counter/ADC or a different unit — see H6.

### F5 — Record framing: a 1-byte type precedes each timestamp
- The byte immediately before every timestamp is a record type. Distribution (session 1): 0x01×25, 0x02×25, 0x04×24, 0x03×23, 0x0d×23, 0x06×13, 0x08×13, 0x07×12, 0x00×1. The small, repeating set {1,2,3,4,6,7,8,13} indicates a **type/channel code**, not a monotonically increasing sequence number.
- Records are **variable-length**: gaps between consecutive timestamp starts are 9 (6×), 13 (87×, dominant), 15 (25×), 29 (4×), 33 (2×), 37 (20×), 41 (2×), 45 (1×), 49 (7×), plus a few outliers (5, 26, 34 — likely false-positive timestamp scans). Gap = 1 + 4(ts) + 4(value) + extra, so the dominant 13-byte gap means 4 extra bytes after the value.

### F6 — Session 2 ends on a clean 9-byte record
- Session 2's final notification is the 9-byte record `02 23 c3 f1 6a 00 00 57 43` (type=0x02, ts=0x6af1c323, value=0x43570000 ≈ 215.0 float32). `capture-analysis-2.md` §4 session 2 notes this as a "small final record, possible end marker."
- Session 1's last notification ends `...32 c2 f1 6a 00 00 40 40` (also a complete record at the stream end).

## 2. Record-structure hypothesis (MEDIUM confidence)

**H1 — Record frame:** `[type:1][timestamp:4][value:4][extra:N]`
- `type` (1 byte): record kind / sensor channel (values {0x01,0x02,0x03,0x04,0x06,0x07,0x08,0x0d}; 0x00 seen once).
- `timestamp` (4 bytes, LE uint32): Unix-epoch seconds, November 2026.
- `value` (4 bytes, LE float32): the sensor reading for that channel.
- `extra` (N ≥ 0 bytes): trailing bytes of uncertain meaning (see H2). The dominant gap of 13 bytes corresponds to N=4.

**H2 — Dominant 13-byte record = type + timestamp + value + 4 extra bytes**
- 87 of 159 session-1 records have a 13-byte gap, i.e. 4 bytes after the float32 value (e.g. type=0x03: `...00 00 00 40 03 03 00 00`; type=0x0d: `...00 00 80 3f 03 03 00 00`). The trailing `03 03 00 00` / `01 04 01 01` / `05 04 00 00` patterns do **not** decode as sensible float32s; they may be a second integer field, flags, a sequence number, or padding. **UNVERIFIED.**

**H3 — type byte = sensor channel / record kind (MEDIUM)**
- Repeating small set {1,2,3,4,6,7,8,13} across both sessions; same type recurs at many timestamps. Plausible mapping (UNCONFIRMED): 0x02 ≈ PM2.5-scale readings (~214–224), 0x08 ≈ 100.0, 0x01 ≈ 4–5, 0x0d ≈ 1–2, 0x07 ≈ large counter (~12355). No units known.

**H4 — Session 2's final 9-byte record may be an end-of-download marker (LOW)**
- It is a minimal record (type+ts+value, no extra bytes) at the stream end, and `capture-analysis-2.md` flags it as a possible end marker. Equally, it may just be the last reading. **No explicit end-of-download command was observed in the capture** (`capture-analysis-2.md` §7.3: termination is timeout/silence-based).

## 3. UNKNOWNs (do not guess)

**Record types → channels: UNMAPPED.** The type codes observed in records
({0x00, 0x01, 0x02, 0x03, 0x04, 0x06, 0x07, 0x08, 0x0d}) identify
sensor channels/kinds, but no type code is mapped to a pollutant or unit
(µg/m³ vs index vs raw counter). Do not assume any mapping — see research
task R14 (docs/handoffs/R14.md) for the channel-mapping work. The only
anchored channel is the live stream: the 7-byte live packet decodes as
PM2.5 = uint16 LE at offset 3 / 1000 in µg/m³.

- U1: Exact field boundaries within the `extra` bytes (is there a second value? flags? sequence number?). The 4-byte trailing field does not decode as a clean float32.
- U2: Units and physical meaning of each type code and of the value field (µg/m³? raw ADC? counter?).
- U3: Meaning of the type=0x07 large values (~12355) — counter, raw sensor, or different unit/scale.
- U4: Presence/location of a checksum or CRC within the record; none is obvious from the byte patterns.
- U5: Whether a true end-of-download marker exists, or termination is purely silence/timeout-based (capture-analysis-2.md §7.4 leaves this unproven).
- U6: Whether session 2 is strictly "newer records only": embedded timestamps overlap session 1's range (session 1 ≈ 0x6af1baef–0x6af1c232; session 2 ≈ 0x6af1c1f6–0x6af1c323), so the download is incremental but not a clean non-overlapping slice.
- U7: Record layout for the truncated Nov 5 capture (all 63 notifications truncated at 19 captured bytes, wire length 29–256; no complete record available there).

## 4. Confidence summary

| Finding | Confidence | Basis |
|---|---|---|
| F1–F5 (stream, timestamps, type byte, float values, variable framing) | HIGH | Measured directly from the btsnoop capture; cross-checked against `capture-analysis-2.md`. |
| H1–H3 (record frame, dominant 13-byte form, type = channel) | MEDIUM | Consistent with all 179 type+timestamp scan hits (178 accepted records; one scan hit — stream offset 1834, rec_len=5, type 0x0d sitting in front of the NEXT record's timestamp — is a false positive correctly rejected because a record needs at least 9 bytes), but `extra` bytes unverified and value units unknown. |
| H4 (end marker) | LOW | Single observation at stream end; capture-analysis explicitly unproven. |

## 5. Suggested next tasks (C3 / R4 follow-on)

- Use `tests/fixtures/history_appcapture_20261109.hex` (29 complete notifications, parseable by `tests/replay/fixture_loader.py`) to write the history record parser (dataclasses for type/ts/value/extra) and unit-test from the fixture (valid, malformed, truncated).
- Determine the `extra` field meaning and whether type=0x07 is a counter; correlate float values against the Nov 9 capture time window if a reference sensor reading is available.
- Confirm end-of-download termination semantics (silence vs explicit marker) before implementing the download state machine.

## Files

- `research/extract_history_notifications.py` — reproducible extraction script (this task's script).
- `tests/fixtures/history_appcapture_20261109.hex` — 29 complete DATA notifications (3488 bytes).
- `tests/fixtures/history_appcapture_20261105.hex` — 0 notifications (all 63 truncated; documented).
- `docs/research/capture-analysis-2.md` — ground-truth btsnoop analysis (session/timing context).
- `docs/handoffs/R4.md` — this task's handoff.

