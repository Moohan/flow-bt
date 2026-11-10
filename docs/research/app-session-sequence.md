# Research — App complete session sequence (history download cycle)

## Source
`research/captures/plume_app_full_20261109.btsnoop` — Android HCI snoop, 3231 btsnoop records, ~2582 s span, two full app sessions.

Re-derived with a pure-Python btsnoop parser (`research/btsnoop_session_seq.py`); tshark/Wireshark not available in this headless environment.

**Direction:** TX = phone -> controller (host), RX = controller -> phone, derived from HCI packet type + ATT opcode semantics (not the unreliable btsnoop direction flag).

**Timestamps:** capture-relative seconds from the per-record 4-byte big-endian microsecond prefix. The btsnoop record timestamp field is constant (~14.89 s) for every record and is NOT used.

**Handle numbers are capture-local (this capture only).** Production code must discover characteristics by UUID, never hardcode handles.

## Connection topology
- ACL handle 0x0042 = the Flow 2 (random address). Two sequential sessions on this single connection handle:
  - Session 1: connect #01480 t=1631.634 s, disconnect t=1709.550 s. Full history: 22 notifications / 9134 bytes.
  - Session 2: connect #02558 t=1829.142 s, disconnect t=1924.163 s. Incremental quick sync: 7 notifications / 1301 bytes (timestamps overlap Session 1; the device retains history across sessions and does not re-fetch all of it).
- ACL handle 0x0041 = unrelated public device; background traffic only, no Flow history or auth on it.

## Handle map (this capture only)
| characteristic | UUID suffix | handle | props | role |
|---|---|---|---|---|
| AUTH | …0201 | 0x002c | read+write | per-session auth write target |
| COMMAND | …0101 | 0x0025 | indicate+write | FETCH_HISTORY target (`0x06`); carries COMMAND indications |
| DATA | …0102 | 0x0028 | notify | history DATA notifications flow here |

## Connection setup — Session 1 (t=1631.634–1634.5 s)
| t_rel_s | dir | opcode | handle | value | notes |
|---|---|---|---|---|---|
| 1631.670 | TX | READ_BY_TYPE_REQ | 0x0001 | — | service discovery starts |
| 1631.743 | RX | READ_BY_TYPE_RSP | — | — | discovery response (record truncated) |
| 1631.744 | TX | READ_BY_GROUP_TYPE_REQ | 0x0001 | — | primary service discovery |
| 1631.777 | RX | READ_BY_GROUP_TYPE_RSP | 0x0106 | 00 09 00 00 18 0a … | service list (truncated) |
| ... | ... | discovery continues (READ_BY_TYPE / READ_BY_GROUP_TYPE bursts) | ... | ... | ... |
| 1633.653 | RX | READ_RSP | 0x3230 | 3a 30 30 3a 30 30 3a 30 30 3a 34 … | string attribute read (truncated) |
| ... | ... | more READ_RSP string reads (device identity strings) | ... | ... | ... |
| 1634.581 | TX | WRITE_REQ | ? | (truncated) | likely CCCD subscription; handle/value unrecoverable |
| 1634.666 | TX | WRITE_REQ | ? | (truncated) | |
| 1634.757 | TX | WRITE_REQ | ? | (truncated) | |

All records in the setup window are marked truncated in the capture (recorder dropped trailing bytes); handles/values beyond the first byte are not recoverable.

## MTU negotiation
**None observed.** No ATT MTU_REQ (0x02) or MTU_RSP (0x03) appears anywhere in the capture — the app does not perform explicit ATT MTU negotiation.

Large DATA notifications (up to ~200 bytes, far above the default ATT MTU-3 = 20 byte payload) are carried on **L2CAP CID 0x0005 (LE-COC)**, which provides an elevated effective MTU. Evidence: Session 2 WRITE_REQ to handle 0x0803 over CID 0x0005 at t=1839.289 s (value `00 78 00 a0 00`) with WRITE_RSP at t=1839.292 s. Production code must not assume a specific MTU and must reassemble chunked notifications.

## Auth write — one per session (WRITE_REQ, response=True)
| t_rel_s | session | dir | opcode | handle | value | notes |
|---|---|---|---|---|---|---|
| 1634.867 | S1 | TX | WRITE_REQ | 0x002c | `3f c2 f1 6a` … | `[AUTH_RESP_S1]`; 4 of 8 bytes, recorder truncated |
| 1831.872 | S2 | TX | WRITE_REQ | 0x002c | `05 c3 f1 6a` … | `[AUTH_RESP_S2]`; 4 of 8 bytes, recorder truncated |

- The static AUTH_KEY from `constants.py` does **not** appear anywhere in the capture (count = 0 over all 142767 bytes).
- The two per-session values differ → AUTH is a per-session key, not static/per-device.
- Bytes 2–3 (`f1 6a`) are common across both sessions; bytes 4–7 unrecoverable due to recorder truncation.
- No ATT read of the AUTH handle exists anywhere in the capture (challenge-nonce hypothesis not supported).

## History download cycle — Session 2 example (ordered table)
One fetch cycle; the same pattern repeats with pagination (`0x06` re-written to request the next chunk).

| t_rel_s | dir | opcode | handle | value | notes |
|---|---|---|---|---|---|
| 1853.284 | RX | INDICATE | 0x0025 | `05` | prior cycle's closing indication |
| 1853.298 | TX | WRITE_REQ | ? | (truncated) | handle/value unrecoverable |
| 1854.005 | RX | NOTIFY | 0x0028 | `00 00 80 3f 28 4e 31 40 02 aa c2 f1 6a 00 00 53 43 …` | history DATA chunk |
| 1854.017 | TX | WRITE_REQ | 0x0025 | `06` | **FETCH_HISTORY** (complete, response=True) |
| 1854.365 | RX | INDICATE | ? | (truncated) | |
| 1854.725 | RX | INDICATE | 0x0025 | `01 02 00` | COMMAND fetch ack |
| 1858.505 | RX | INDICATE | 0x0025 | `05` | COMMAND status |
| 1858.526 | TX | WRITE_REQ | ? | (truncated) | |
| 1858.865 | RX | NOTIFY | 0x0028 | `02 e7 c2 f1 6a 00 00 56 43 01 04` | DATA chunk |
| 1858.880 | TX | WRITE_REQ | 0x0025 | `06` | FETCH_HISTORY (pagination) |
| 1859.225 | RX | INDICATE | ? | (truncated) | |
| 1859.585 | RX | INDICATE | 0x0025 | `01 02 00` | COMMAND fetch ack |
| 1860.484 | RX | INDICATE | 0x0025 | `05` | COMMAND status |
| 1860.497 | TX | WRITE_REQ | ? | (truncated) | |
| 1860.845 | RX | NOTIFY | 0x0028 | `07 e7 c2 f1 6a 00 e0 3f 46` | DATA chunk (final, short) |
| 1860.857 | TX | WRITE_REQ | 0x0025 | `06` | FETCH_HISTORY (end probe — no more data) |
| 1861.204 | RX | INDICATE | ? | (truncated) | |
| 1861.385 | RX | INDICATE | 0x0025 | `05` | COMMAND status |
| 1861.573 | TX | WRITE_REQ | ? | (truncated) | |
| 1861.744 | RX | INDICATE | 0x0025 | `01 02 00` | COMMAND fetch ack |
| 1861.925 | RX | NOTIFY | 0x0028 | `0d e7 c2 f1 6a ae 2f 37 40 …` | DATA chunk |
| 1861.932 | TX | WRITE_REQ | 0x0025 | `06` | FETCH_HISTORY |
| 1862.284 | RX | INDICATE | ? | (truncated) | |
| 1862.648 | RX | INDICATE | 0x0025 | `01 02 00` | COMMAND fetch ack |

(Session 2 then pauses; the last event is t=1912.865 s RX INDICATE 0x0025 `05`, followed by ~4 s silence, then disconnect at t=1924.163 s.)

### Write types observed
- All phone->device history/auth writes are **ATT WRITE_REQ (0x12)** with response=True. No WRITE_CMD (0x14) used for AUTH or FETCH_HISTORY.
- CCCD subscriptions at session start are WRITE_REQs (handle/value truncated in capture).

## ACTIVATE keep-alive
**No explicit ACTIVATE (0x02) WRITE_REQ is visible as a distinct complete write in this download cycle.** The complete phone->device writes are only AUTH (0x002c) and FETCH_HISTORY `06` (0x0025). The truncated WRITE_REQs cannot be confirmed as keep-alives.

Note: on the PC live-stream work (R2), ACTIVATE 0x02 every 5 s produces 7-byte `01 02 00 XX XX 00 00` readings on the COMMAND indication channel; that cadence is not reproduced as a distinct write in this download capture. No keep-alive is required to be modeled for this cycle.

## Truncated records
The btsnoop recorder dropped trailing bytes on many records (`incl_len` < original length). These appear as "(truncated)" above; exact handle/value is not recoverable. They cluster at session setup (likely CCCD subscriptions) and between fetch steps.

## Proven fetch sequence (specification for implementation)
1. Connect; discover services/characteristics by UUID (never hardcode handles).
2. Subscribe to DATA notifications (CCCD) and COMMAND indications (CCCD) **before** any history command.
3. Per-session 8-byte AUTH write to the AUTH value handle (WRITE_REQ, response=True). Value is **not** `constants.py` AUTH_KEY; its derivation is an open question.
4. Write bare `0x06` to COMMAND (WRITE_REQ, response=True) — FETCH_HISTORY.
5. Expect COMMAND indications (`01 02 00` / `05`) on COMMAND; collect DATA notifications on DATA; reassemble MTU chunks.
6. Paginate: repeat `0x06` to request the next chunk.
7. Terminate on ~4 s of silence after a `0x06` probe returns no further DATA. Never send a delete/ack command (none observed; FORBIDDEN rule stays).
8. Re-subscribe CCCDs after reconnect; clean disconnect.

## Files
- `docs/research/app-session-sequence.md` — this document.
- `research/btsnoop_session_seq.py` — parser used to derive the table (writes `research/captures/session_seq_0042.txt`).
- `research/btsnoop_setup_scan.py` — setup-window ATT opcode scan.
- `research/btsnoop_raw_dump.py` — raw record dumps for verification.
- Capture (gitignored, never committed, no MAC/secret): `research/captures/plume_app_full_20261109.btsnoop`.


