# Research — R10 ATT-level timeline and reference sequence (R13 STAGE 2)

**Role:** Researcher (analysis only; no hardware interaction for this part).
**Status:** complete.
**Source:** `research/captures/plume_app_full_20261109.btsnoop` (gitignored app btsnoop HCI snoop, two app sessions on one Flow 2 connection; never committed).
**Decoder:** `research/r10_att_decode.py` (pure-Python btsnoop + ATT parser; see §1).
**Related:** `docs/research/capture-analysis-2.md` (ground-truth analysis of the same capture), `docs/handoffs/capture-analysis-2.md`, `docs/research/auth-value-structure.md` (R13 time-sync AUTH model).

## 1. Method

btsnoop record layout: `[orig_len(4)][incl_len(4)][flags(4)][drops(4)][ts(8)]` + pdata, where pdata =
`[4-byte relative-ts prefix (BE uint32 microseconds)][HCI type][HCI payload]`. The capture's 8-byte hdr_ts field is constant
(14.89 s) for every record, so relative time = prefix_us − base_us, where base_us is the record-0 prefix (537319121 us =
537.319 s). These t= values match `docs/research/capture-analysis-2.md` §8 and `research/captures/conn_0042.txt`.

Direction is inferred from ATT opcode semantics (the capture's direction bit is not reliable per capture-analysis-2 §2):
phone→device (TX): WRITE_REQ 0x12, READ_REQ 0x0a, READ_BY_TYPE_REQ 0x08, READ_BY_GROUP_TYPE_REQ 0x0e;
device→phone (RX): NOTIFICATION 0x1b, INDICATION 0x1d, READ_RSP 0x0b, etc. All timeline entries below are on ACL connection
handle 0x0042 (the Flow 2); the unrelated public-address connection 0x0041 is excluded.

ATT payloads are taken from the captured bytes; this capture truncates some L2CAP payloads by 4 bytes, so multi-byte values that
extend past the capture cut are reported as "captured N bytes".

## 2. Session 1 — connect → first DATA notification

| t (s) | dir | event | detail |
|---|---|---|---|
| 1631.634 | RX | connect | Connection 0x0042 established (capture-analysis-2.md §8) |
| 1631.668–1632.49 | TX/RX | GATT discovery | Read By Type / Read By Group Type exchanges discover the services and characteristics |
| 1634.867 | TX | WRITE_REQ | AUTH handle=0x002c value=`3f c2 f1 6a …` (8-byte per-session AUTH write; bytes 4-7 not captured — capture truncation; see §4) |
| 1635.200 | RX | INDICATION | COMMAND handle=0x0025 value=`01 02 00` |
| 1635.380 | RX | INDICATION | COMMAND handle=0x0025 value=`05` |
| 1635.519 | RX | NOTIFICATION | DATA handle=0x0028 — **first history DATA notification**, len=244, value=`03 ef ba f1 6a 00 00 00 40 03 …` |
| 1635.706 | TX | WRITE_REQ | COMMAND handle=0x0025 value=`06` — **first pagination write, sent AFTER the first DATA notification** |
| 1635.876–1680.747 | RX/TX | interleaved | Further DATA notifications (244-byte chunks) interleaved with `06` pagination writes (1635.876, 1636.250, 1636.788, …) and COMMAND `01 02 00` / `05` indications |
| 1680.747 | RX | NOTIFICATION | DATA handle=0x0028 — last history DATA notification of session 1 |
| 1709.550 | RX | disconnect | Connection 0x0042 terminated (capture-analysis-2.md §8) |

The session-1 AUTH write (`3f c2 f1 6a …`) decodes under the R13 time-sync model to a Unix timestamp on 2026-11-09 (same day as
this Nov 9 capture), consistent with bytes 2-3 = `f1 6a` (see docs/research/auth-value-structure.md §2).

## 3. Session 2 — reconnect → second download

| t (s) | dir | event | detail |
|---|---|---|---|
| 1829.142 | RX | connect | Connection 0x0042 re-established (same random address; capture-analysis-2.md §8) |
| 1831.872 | TX | WRITE_REQ | AUTH handle=0x002c value=`05 c3 f1 6a …` (second per-session AUTH write; bytes 4-7 not captured) |
| 1831.9–1919.3 | RX/TX | download | DATA notifications and interleaved `06` pagination writes, same pattern as session 1 |
| 1919.346 | RX | NOTIFICATION | DATA handle=0x0028 — last history DATA notification of session 2 |
| 1924.163 | RX | disconnect | Connection 0x0042 terminated (capture-analysis-2.md §8) |

Per capture-analysis-2.md §3: exactly one 8-byte AUTH write per session; session 2 re-wrote AUTH (per-connection AUTH write is the proven pattern — re-subscribe CCCDs after reconnect, re-write AUTH per connection).

## 4. Negative observations (whole-capture search)

The complete capture was searched for each of the following; none occurs on connection 0x0042:

- **CCCD writes:** no WRITE_REQ/WRITE_CMD to handles 0x0026 / 0x0029 / 0x002d (the CCCDs of AUTH/COMMAND/DATA) in either session. Notifications/indications flow without an observed subscription write in this capture.
- **MTU exchange:** no ATT_MTU_REQ (0x02) / MTU_RSP (0x03) on L2CAP signaling CID 0x0005. The connection uses the stack-negotiated MTU (247 bytes on this Windows 11/WinRT machine, logged by `client.mtu_size`).
- **`0x02` / `0x03` writes:** no WRITE_REQ/WRITE_CMD to COMMAND handle 0x0025 with value `02` or `03` in either session.
- **`01 05 00` write:** no WRITE_REQ/WRITE_CMD to COMMAND with value `01 05 00`. The fetch trigger observed in this capture is `06` (sent after data starts flowing).
- **ATT confirmations:** no HANDLE_VALUE_CNF (0x1e) on CID 0x0004 in either session; indications are not seen being confirmed in the capture (bleak/WinRT sends confirmations automatically).

Consequently there is no "first visible CCCD write" in this capture; the timeline above therefore starts at connect and GATT discovery.

## 5. Reference sequence

The one-block reference sequence a PC client must reproduce (from first GATT discovery to first DATA notification, session 1). Write types and ATT confirmation handling are as observed in the capture:

```
1. Connect to the sensor; discover services by UUID (never hardcode handles).
   Service base: 30390000-4E55-4C10-9DCE-B654F35FDF99; in this capture the Flow
   characteristics live under services 30390100 (COMMAND/DATA) and 30390200 (AUTH):
     AUTH   30390201 …0201  handle 0x002c  (write, read)   [session-specific handle — discover by UUID]
     COMMAND 30390101 …0101  handle 0x0024  (write, indicate)
     DATA    30390102 …0102  handle 0x0027  (notify)
   CCCDs are at characteristic handle + 1 (0x2902 descriptor).
2. (No CCCD writes or MTU exchange are observed in this capture; subscriptions and
   MTU negotiation are handled by the OS/stack. bleak/WinRT negotiates MTU = 247
   automatically and sends ATT Confirmations for indications.)
3. TX → WRITE_REQ (response=True) AUTH ← 8-byte AUTH payload.
   Under the R13 time-sync model: payload = unix_seconds (u32 LE) +
   ms_since_UTC_midnight (u32 LE), sampled from a single clock sample.
4. RX ← INDICATION COMMAND ← `01 02 00`   (observed 0.33 s after the AUTH write)
5. RX ← INDICATION COMMAND ← `05`         (observed 0.18 s after `01 02 00`)
   (No ATT confirmation for `05` is visible in the capture; the stack handles it.)
6. RX ← NOTIFICATION DATA ← first history DATA notification (observed 0.14 s after `05`);
   reassemble MTU chunks and parse history records per docs/research/history-record-layout.md.
7. TX → WRITE_REQ (response=True) COMMAND ← `06` <4-byte opaque cursor>  (pagination;
   observed sent AFTER the first DATA notification; re-request per chunk until silence
   indicates end of download — capture-analysis-2.md §7.2).
```

## 5. Notes on discrepancies with earlier write-ups

- R12 §Additional observation claimed the app's successful sequence is
  `AUTH → COMMAND 0x02 → COMMAND 0x03 → COMMAND 01 05 00 → DATA`. This capture
  (R10, the same successful app download) shows **no `02`/`03` writes and no
  `01 05 00` write**: the sequence here is `AUTH → 01 02 00 → 05 → DATA → 06 …`.
  R13 STAGE 3 hardware testing (research/r13_positive_control.py, docs/handoffs/R13.md)
  confirmed that `01 05 00` with the `02`/`03` preamble DOES produce DATA on real
  hardware, so both trigger forms are accepted by the firmware; the R10 capture simply
  uses `06` as the pagination/fetch trigger.
- capture-analysis-2.md §7.2 describes `0x06` as FETCH_HISTORY; this timeline
  corroborates it: every `06` write is followed by further DATA notifications.
