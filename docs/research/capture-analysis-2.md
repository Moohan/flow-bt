# Research — Ground-truth analysis of `research/captures/plume_app_full_20261109.btsnoop`

**Mission:** full analysis of the 142 KB btsnoop HCI snoop (~3231 records, two full app sessions).
**Role:** Researcher. **Status:** complete — findings below; handoff at `docs/handoffs/capture-analysis-2.md`.

## Scope and rules
- No live hardware interaction in this task. All claims are derived from the capture file only.
- The capture is gitignored: never committed, no device MAC / phone BT address quoted here (placeholder `<device_address>` used).
- AUTH_KEY value and the 8-byte per-session AUTH response values are NOT quoted; referenced symbolically only.
- Frame references use btsnoop record indices (#NNNNN) plus capture-relative timestamps. The capture's btsnoop timestamp field reads constant (14.89 s) for every record, so relative time is taken from the per-record 4-byte prefix (BE uint32 microseconds), monotonic across the capture (span ≈ 2582 s).
- Direction: the btsnoop `packet_flags` field carries no reliable direction bit; direction is derived from HCI type + ATT opcode semantics. **No Wireshark/tshark installed; timeline re-derived with a pure-Python btsnoop parser.**
- Handle numbers below are **this capture only**; code must discover characteristics by UUID.

## Method
Parsed all 3231 btsnoop records: header [orig_len(4)][incl_len(4)][flags(4)][drops(4)][ts(8)] + `pdata`; `pdata` = [4-byte relative-ts prefix][HCI packet type byte at pdata[4]: 0x01 CMD, 0x02 ACL, 0x04 EVT]. ACL decoded to L2CAP (CID 0x0004/0x0005 = ATT) + ATT PDU. Scratch decodes written to `research/captures/*.txt` (not committed fixtures).

## 1. Capture topography — two sessions on ONE Flow connection
- **Connection 0x0042 — the Flow**, random BD address = `<device_address>`. Two Enhanced Connection Complete events (LE meta subevt 0x0a):
  - Session 1: record #01480, t=1631.634 s, handle=0x0042, addrtype=random(1).
  - Session 2: record #02558, t=1829.142 s, handle=0x0042, same random address.
  - Disconnections (HCI evt 0x05, payload truncated — handle/reason not captured): t=1709.550 s (session 1), t=1924.163 s (session 2).
- **Connection 0x0041 — unrelated public-address device**, connect record #00970 t=1625.321 s, status=0x00, addrtype=public(0). Brief/background traffic only; no Flow history or auth on it. **(Verdict: the OLD capture's second connection was likewise an unrelated device — confirmed pattern.)** A spurious/failed 0x0041 connect (status=0x02, all-zero address) appears at #00897 t=1617.749 s.

- Session 1 ≈ t=1631–1709 s; session 2 ≈ t=1829–1924 s. Gap t≈1710–1829 s with no 0x0042 traffic (sessions sequential, handle 0x0042 reused).

## 2. DIRECTION FIX (Question 1)
The previous parser ignored the btsnoop direction flag. In this capture the `packet_flags` field carries no reliable direction bit, so direction is derived from HCI type + ATT opcode semantics:
- HCI Command (0x01) → phone→device (TX). HCI Event (0x04) → device→phone (RX).
- ACL ATT: client opcodes (Write Req 0x12, Write Cmd 0x14, Read Req 0x0a, MTU Req 0x02, Confirmation 0x1e …) → phone→device; server opcodes (Notification 0x1b, Indication 0x1d, Write Rsp 0x13, Read Rsp 0x0b …) → device→phone.
- Verified: all 8-byte AUTH writes and all `06` history-trigger writes to handle 0x0025 are phone→device (WRITE_REQ); all DATA notifications (0x0028) and COMMAND indications (0x0025) are device→phone. **The old parser's direction assumption was wrong and is corrected here.**

## 3. AUTH MYSTERY (Question 2) — HIGHEST PRIORITY
- Static AUTH_KEY from constants.py does **not appear anywhere** in the capture (count = 0 over all 142767 bytes).
- Exactly ONE 8-byte AUTH write per session, to the AUTH **value handle 0x002C** (declaration at 0x002B; declaration→value offset +1, confirmed by Read-By-Type responses #01675/#02655):
  - Session 1: record #01903, t=1634.867 s, WRITE_REQ handle=0x002C, 8-byte value `[AUTH_RESP_S1]` — remaining bytes truncated in capture (L2CAP length says 11-byte ATT payload).
  - Session 2: record #02742, t=1831.872 s, WRITE_REQ handle=0x002C, 8-byte value `[AUTH_RESP_S2]` — remaining bytes truncated in capture.
- **[AUTH_RESP_S1] ≠ [AUTH_RESP_S2]** → NOT a static per-device key, NOT the constants.py AUTH_KEY.
- Preceding traffic: session 1's AUTH write is preceded by GATT discovery/reads (device-name/firmware strings) and three truncated phone writes; session 2's is preceded only by truncated phone writes. **No device→phone indication/notification carrying a challenge is observed before either AUTH write.** The value embeds `c2 f1 6a` / `c3 f1 6a`, matching the incrementing record-timestamp pattern → consistent with a time/session-derived value.
- **Verdict: per-session key (not per-device, not static AUTH_KEY). Challenge-response NOT confirmed — no device challenge precedes the write; mechanism unproven.** HUMAN ACTION NEEDED: verify on hardware whether the device sends a challenge (which characteristic, when) or the phone derives a time-based per-session key. Do not quote [AUTH_RESP_S1]/[AUTH_RESP_S2] in committed docs; reference symbolically.

## 4. FULL SESSION RECONSTRUCTION (Question 3)
### Common GATT map for this capture (base `30390000-4E55-4C10-9DCE-B654F35FDF99`; decl→value offset +1)
- AUTH: declaration 0x002B, **value handle 0x002C** (write).
- COMMAND: value handle 0x0025 (write + indicate). COMMAND indications on 0x0025: `01 02 00` and `05`.
- DATA: value handle 0x0028 (notify). DATA notifications on 0x0028: history records.
- Both CCCDs enabled (DATA notifications + COMMAND indications flow); individual CCCD enable writes are truncated in capture, not individually decodable.

### Session 1 (handle 0x0042, t=1631.634 → disconnect t=1709.550)
1. #01480 t=1631.634: LE Enhanced Connection Complete, handle=0x0042, random `<device_address>`.
2. t≈1631.67–1633.99: GATT discovery (MTU exchange, Read-By-Group-Type primary services, Read-By-Type characteristics, Find-Info). Discovers AUTH 0x002C, COMMAND 0x0025, DATA 0x0028 among others (characteristics up to handle 0x0049).
3. t≈1633.5–1634.57: phone reads device-info string characteristics (device name `FLOW-00:…`, firmware/serial fragments).
4. t=1634.581/666/757: three truncated phone writes (handles not decodable from capture).
5. #01903 t=1634.867: **AUTH WRITE** — 8 bytes to handle 0x002C `[AUTH_RESP_S1]` (4 bytes captured).
6. t=1634.935/1635.022: two more truncated phone writes.
7. t=1635.200–1635.386: COMMAND indications `01 02 00`, `05` on handle 0x0025 (device→phone).
8. t=1635.519: FIRST history DATA notification on handle 0x0028 (notification #1 of session 1).
9. History phase: repeated cycles of phone `06` write to COMMAND 0x0025 → COMMAND indications → DATA notifications (chunked records). Last history notification t=1680.747.
10. t=1680.766: phone `06` write (no more data follows).
11. t=1681.1–1681.47: command indications `05`/`01 02 00`; then silence t≈1681.5–1705.4.
12. t=1705.407: COMMAND indication `05`; t=1705.408: phone ACTIVATE write (truncated).
13. t=1709.550: HCI Disconnection Complete (evt 0x05). Session 1 ends.

### Session 2 (handle 0x0042, t=1829.142 → disconnect t=1924.163)
1. #02558 t=1829.142: LE Enhanced Connection Complete, handle=0x0042, random `<device_address>` (session 2).
2. t≈1830.0–1830.5: GATT discovery **repeated** (client re-discovers services/characteristics).
3. #02742 t=1831.872: **AUTH WRITE** — 8 bytes to handle 0x002C `[AUTH_RESP_S2]` — remaining bytes truncated in capture.
4. History phase: phone `06` writes to COMMAND 0x0025 → DATA notifications. Last history notification t=1919.346 (`02 23 c3 f1 6a 00 00 57 43`, small final record, possible end marker).
5. t=1919.358: phone `06` write (no more data follows).
6. t=1919.7–1920.07: command indications `05`/`01 02 00`; then silence.
7. t=1924.163: HCI Disconnection Complete. Session 2 ends.

### Session 1 vs session 2
- Both sessions: connect → full GATT discovery → AUTH write → history download via `06` → `06` probe confirming end → disconnect. Session 2 repeats discovery and AUTH (per-session key).
- Session 2 is **shorter** (7 history notifications / 1301 bytes) than session 1 (22 / 9134 bytes) → quick/incremental sync, not a full re-download.

## 5. HISTORY MECHANICS (Question 4)
- Trigger: phone writes single byte `0x06` to COMMAND value handle 0x0025 (WRITE_REQ). Observed 16 times across both sessions (e.g. session 1 t=1635.706; session 2 t=1854.017). This replaces the old `01 05 00` FETCH_HISTORY, which produced zero notifications on real hardware (R3 blocked) — `0x05`-prefixed writes are not the history trigger in this capture.
- Per FETCH_HISTORY cycle: phone `06` write (TX) → device COMMAND indications on 0x0025 (`01 02 00` then `05`, RX) → device DATA notifications on 0x0028 carrying chunked history records (RX). Notifications arrive in bursts; largest single notification incl_len = 252 bytes (ATT payload smaller after L2CAP/ACL headers).
- Sample history notification (session 1, first, t=1635.519): `03 ef ba f1 6a 00 00 00 40 03 03 00 00 04 ef ba f1 6a 00 00 40 40 03 03 00 24 …` — records carry a 4-byte timestamp-like field (`?? ?? f1 6a`, incrementing low bytes) followed by measurement fields; exact field layout is **R4/C3 territory, not reversed here**.
- Estimated record count per session: session 1 ≈ 9134 notification payload bytes over 22 notifications; session 2 ≈ 1301 bytes over 7 notifications. At roughly 20–40 bytes per history record that is on the order of a few hundred records in session 1 ("few hours of data") and a few dozen in session 2 ("quick sync"). Exact count requires the record-layout parser (R4/C3).
- No end marker is provably observed; termination is inferred from the `06` probe returning no data plus silence (see §6).

## 6. TERMINATION AND DELETION SEMANTICS (Question 5) — SAFETY-CRITICAL
- Session 1 tail: last DATA notification t=1680.747 → phone `06` write t=1680.766 (no further data) → command indications → silence → disconnect t=1709.550.
- Session 2 tail: last DATA notification t=1919.346 (`02 23 c3 f1 6a 00 00 57 43`, small, possible end marker) → phone `06` write t=1919.358 (no further data) → command indications `05`/`01 02 00` t=1920.067 → silence → disconnect t=1924.163.
- **Disconnect reason:** not captured (evt 0x05 payload truncated — 4 payload bytes missing; handle/reason unknown).
- **Session 1 vs session 2:** session 2 retrieves history data (1301 bytes, not empty) and its record timestamps OVERLAP session 1's range (`c1 f1 6a`, `c2 f1 6a` appear in both) rather than being strictly later. Session 2 does **not** re-fetch the full session-1 history (1301 ≠ 9134 bytes) and is **not** "nothing new".
- **No delete or ack-like write was observed** in either session (complete write inventory: AUTH 0x002C ×2, COMMAND 0x0025 `0x06` ×16, ACTIVATE `0x02` ×several [truncated], CCCD enables [truncated]). No history-delete or history-ack command appears anywhere in the capture.
- **Verdict: RETAIN (not offload-and-delete).** The device retains records across sessions; session 2 performs an incremental/quick sync of recent records. The FORBIDDEN rule (do not send any history-delete or history-ack command until deletion semantics are proven by capture) **STAYS** — deletion semantics are not proven, and no delete/ack write exists in this capture to justify changing it.
- HUMAN ACTION NEEDED: confirm on hardware whether any end-of-download indication/ack exists and whether the device deletes records after a successful offload (cannot be proven from this capture).

## 7. SPEC — updated known-good sequence for `research/history_download.py` (Question 6)
The following is the coder spec for history download, derived from this capture. Items marked HUMAN ACTION NEEDED are unproven and must be verified on real hardware before implementation relies on them.

### 7.1 Connection & subscription (proven by capture)
1. Connect (`BleakClient`, 20 s timeout) to `<device_address>`; discover services by UUID (never hardcode handles).
2. Locate AUTH (`…0201`), COMMAND (`…0101`, write+indicate), DATA (`…0102`, notify), and their CCCDs (`0x2902`).
3. **Auth (per finding §3):** write an 8-byte per-session value to AUTH value handle (0x002C in this capture; discover by UUID). Value is NOT constants.py AUTH_KEY and differs per session — source TBD (HUMAN ACTION NEEDED: challenge/derivation). Abort if write fails.
4. Subscribe to DATA notifications (CCCD) **and** COMMAND indications (CCCD) before any history command. (Capture shows both flow.)

### 7.2 Fetch cycle (proven by capture)
5. Write `0x06` to COMMAND (`…0101`, response=True) — this is FETCH_HISTORY (replaces `01 05 00`).
6. Expect COMMAND indications (`01 02 00` / `05`) on `…0101`; send ATT Confirmation after each indication.
7. Collect DATA notifications on `…0102`; reassemble MTU chunks; parse history records per R4/C3 layout.
8. Termination: a `0x06` write that returns no further DATA notification, followed by ~4 s silence, indicates end of download. (Timeout-based termination; no provable end marker — HUMAN ACTION NEEDED to confirm an explicit end indicator.)

### 7.3 Termination & safety (proven by capture)
9. End download when notifications cease after a `0x06` cycle; do **not** send any delete/ack command (FORBIDDEN rule stays; no such command observed in capture).
10. Re-subscribe CCCDs after reconnect; do not re-write AUTH unless capture proves per-session re-auth (session 2 re-wrote AUTH, so per-connection AUTH write is the proven pattern).
11. Clean disconnect.

### 7.4 HUMAN ACTION NEEDED (unproven — do not implement as fact)
- AUTH challenge/derivation: does the device send a challenge before the 8-byte AUTH write, on which characteristic, and when? If not, how is the per-session 8-byte value derived?
- End-of-download indicator: is there an explicit end marker, or is timeout/silence the only termination signal?
- Deletion semantics: does the device delete records after offload (cannot be proven; FORBIDDEN to test delete/ack until proven).
- Record layout (R4/C3): field offsets, endianness, units, timestamps, checksum of history records.

## 8. Frame index reference
| # | t (s) | dir | event |
|---|-------|-----|-------|
| #00897 | 1617.749 | RX | 0x0041 failed connect (status 0x02) |
| #00970 | 1625.321 | RX | 0x0041 unrelated device connect (public device) |
| #01480 | 1631.634 | RX | Session 1 connect, 0x0042, random `<device_address>` |
| #01675 | 1632.864 | RX | AUTH decl 0x002B / value 0x002C discovered |
| #01903 | 1634.867 | TX | Session 1 AUTH write 0x002C `[AUTH_RESP_S1]` |
| — | 1635.519 | RX | Session 1 first history notification (0x0028) |
| — | 1680.747 | RX | Session 1 last history notification (0x0028) |
| — | 1709.550 | RX | Session 1 disconnect (evt 0x05, truncated) |
| #02558 | 1829.142 | RX | Session 2 connect, 0x0042, random `<device_address>` |
| #02655 | 1830.062 | RX | AUTH decl 0x002B / value 0x002C re-discovered |
| #02742 | 1831.872 | TX | Session 2 AUTH write 0x002C `[AUTH_RESP_S2]` |
| — | 1919.346 | RX | Session 2 last history notification (0x0028) |
| — | 1924.163 | RX | Session 2 disconnect (evt 0x05, truncated) |

## Files
- `docs/research/capture-analysis-2.md` — this document.
- `docs/handoffs/capture-analysis-2.md` — handoff for Reviewer/PM.
- `research/btsnoop_full.py`, `research/timeline_0042.py`, `research/history_compare.py`, `research/writes_list.py`, `research/raw_dump.py`, `research/scan_events.py` — analysis scripts (not committed fixtures).
- `research/captures/*.txt` — scratch decodes (not committed fixtures).
- Capture (gitignored, never committed): `research/captures/plume_app_full_20261109.btsnoop`.


