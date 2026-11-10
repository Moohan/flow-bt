# Research — Protocol hypothesis board and capture-analysis plan (R2/R3 unblock)

**Status:** proposed — analysis/planning document only; no hardware interaction performed in this task  
**Role:** Researcher  
**Purpose:** Unblock R2 (live stream) and R3 (history download), both blocked on DATA-notification silence. The HCI capture of the official app session has now landed (`research/captures/plume_app_full_20261109.btsnoop`, ~3231 records, two app sessions) and been analyzed in `docs/research/capture-analysis-2.md`; this document's hypotheses are updated with the capture's verdicts below. 
**Inputs:** `docs/research/gatt-dump.md` (R1, handle map), `docs/research/live-stream.md` (R2), `docs/research/history-download.md` (R3), handoffs `docs/handoffs/R1.md`–`R3.md`, mission context (app shows live 'NOW' values while a 'Loading data history...' progress bar runs concurrently; HCI capture to be taken by James).

## Rules for this document
1. **No live hardware interaction.** This document plans analysis of a capture; it performs none.
2. **Every hypothesis is falsifiable.** Each states the exact capture evidence that would confirm it *and* the exact evidence that would kill it.
3. **Speculation is labeled** with `[SPECULATION]`. Any mechanism paragraph not grounded in a file on disk is speculation by default.
4. **No claim of "verified" or "confirmed" appears without a file-on-disk trace** (fixture or research-doc path cited). Mission-context claims (app UI behavior) are explicitly unverified until the capture lands.
5. **On-device history is irreplaceable.** Any command that could cause the device to delete or ack history data is FORBIDDEN in PC-client experiments until the HCI capture proves the deletion semantics (Section C).
6. **Do not fabricate.** No capture data, fixture content, filenames, or findings are invented here. The HCI capture is `research/captures/plume_app_full_20261109.btsnoop`, analyzed in `docs/research/capture-analysis-2.md`.

## 1. Ground truth inventory (verified from files on disk)

| # | Claim | File trace | Confidence |
|---|-------|------------|------------|
| G1 | Full GATT table dumped: 10 services; custom service base `30390000-4E55-4C10-9DCE-B654F35FDF99`; COMMAND `…0101` handle 36 (write,indicate, CCCD 38), DATA `…0102` handle 39 (notify, CCCD 41), AUTH `…0201` handle 43 (read,write); Battery `0x2A19` handle 32 | `tests/fixtures/gatt_table.hex`; `docs/research/gatt-dump.md` §2 | **Verified** — recorded verbatim from the device |
| G2 | AUTH_KEY `a5 97 14 69 30 b0 13 03` accepted by `write_gatt_char(..., response=True)` | `tests/fixtures/gatt_table.hex` (console log); `docs/research/gatt-dump.md` §3 | **Verified** — this device, this session |
| G3 | ACTIVATE `0x02` writes to COMMAND accepted every ~5 s; link stayed up for full window | `tests/fixtures/gatt_table.hex`; `docs/research/gatt-dump.md` §4 | **Verified** — this session |
| G4 | Battery read `0x2A19` works → 100%, raw=64 | `tests/fixtures/live_20261105_142516Z.hex`, `live_20261105_142628Z.hex`; `docs/research/live-stream.md` §2 | **Verified** |
| G5 | Zero DATA notifications under all tested conditions: live phases P1/P2 (ACTIVATE `0x02`, alt bytes `0x01`/`0x03`) and `FETCH_HISTORY 01 05 00` for 90 s | `tests/fixtures/live_20261105_142516Z.hex`, `live_20261105_142628Z.hex`, `history_20261105_144752Z.hex`; `docs/research/live-stream.md` §4; `docs/research/history-download.md` §2 | **Verified (observation only)** — cause UNKNOWN |
| G6 | `FETCH_HISTORY 01 05 00` write accepted (response=True), command write logged with timestamp | `tests/fixtures/history_20261105_144752Z.hex`; `docs/research/history-download.md` §2 | **Verified** (write acceptance only; no download observed) |
| G7 | Extra custom services `30390300`, `30390400`, `30390500` with read/write/notify characteristics exist, absent from `constants.py` | `tests/fixtures/gatt_table.hex`; `docs/research/gatt-dump.md` note | **Verified** (existence); purpose UNKNOWN |
| G8 | Static AUTH_KEY from constants.py does NOT appear anywhere in the capture (count = 0 over all 142767 bytes) | `docs/research/capture-analysis-2.md` §3 | **Verified** — capture analysis |
| G9 | One 8-byte AUTH write per session to AUTH value handle 0x002C (decl 0x002B, decl→value offset +1); values differ per session (4 of 8 bytes captured each) → per-session key, not static/per-device | `docs/research/capture-analysis-2.md` §3, records #01903/#02742 | **Verified** — capture analysis |
| G10 | No device→phone challenge indication/notification precedes either AUTH write → challenge-response NOT confirmed from capture | `docs/research/capture-analysis-2.md` §3 | **Verified** (negative observation) |
| G11 | History trigger = phone `0x06` write to COMMAND value handle 0x0025 (16× across sessions); produces DATA notifications on 0x0028. `01 05 00` yields zero notifications | `docs/research/capture-analysis-2.md` §5, records #01969/#02785 | **Verified** — capture analysis |
| G12 | History flows on SINGLE connection 0x0042 (Flow, random `<device_address>`); two sessions (#01480 t=1631.634s, #02558 t=1829.142s). Connection 0x0041 = unrelated public device (#00970), no history/auth on it | `docs/research/capture-analysis-2.md` §1, records #01480/#02558/#00970 | **Verified** — capture analysis |
| G13 | No history-delete or history-ack write observed in either session; FORBIDDEN rule stands | `docs/research/capture-analysis-2.md` §6 | **Verified** — capture analysis |

| G14 | Live readings on real hardware are **7-byte** packets `01 02 00 XX XX 00 00` with PM2.5 = uint16 LE at offset 3 / 1000 (not 20-byte float32). Observed on DATA channel in 2 R2 live probe sessions and on COMMAND channel in the live-polish run. | `research/captures/logs/live_probe_attempt2_20261105_165924Z.log`, `live_probe_attempt3_20261105_170053Z.log`, `live-polish-20261109_161436Z.log` | **Verified** — recorded from real hardware |

| G15 | Live readings can arrive on the **COMMAND indication channel** (`…0101`), not only on DATA. The live-polish run captured `01 02 00 c0 84 00 00` (33.984 µg/m³) on COMMAND right after ACTIVATE; probes that only counted DATA notifications reported "0 live" despite the device talking. | `research/captures/logs/live-polish-20261109_161436Z.log` line 16 | **Verified** — recorded from real hardware |

| G8 | `LIVE_DATA_PACKET_SIZE = 20`; PM2.5 = float32 LE at offset 8 | `src/flow_bt/constants.py`, `src/flow_bt/protocol.py`; `tests/fixtures/synthetic_live.hex` is **synthetic only — not ground truth** | **UNVERIFIED** against real hardware (no real 20-byte packet ever captured) |
| G9 | Mission context: app shows live 'NOW' values while 'Loading data history...' bar runs; HCI capture forthcoming | Mission context only — no file on disk yet | **UNVERIFIED** until capture lands |

**Handle caution:** handle numbers in `gatt_table.hex` (36/39/41/43…) are per-device/per-session (R2 reviewer finding #3). Re-derive handles from the HCI capture itself; never hardcode them.

## 2. Section A — Numbered hypothesis board

Each hypothesis lists: mechanism (labeled `[SPECULATION]` where not evidenced), a falsifiable prediction, the exact Wireshark evidence that would confirm it, and the exact evidence that would kill it.

### Group 1 — Live stream (unblock R2)

**H1 — The app starts the live stream with a write other than ACTIVATE 0x02 on COMMAND.**
- Mechanism: The Flow 2 does not stream until the app sends a start-sensing/start-stream command. ACTIVATE `0x02` and alt bytes `0x01`/`0x03` all produced zero notifications (R2), so the trigger may be a different command byte/payload on COMMAND, or a write to one of the undocumented services `30390300`/`30390400`/`30390500`. `[SPECULATION]`
- Prediction: In the app-session capture, the first DATA notification (btatt Handle Value Notification on the DATA handle) occurs only after a specific ATT write; zero notifications between subscribe and that write.
- Confirm: Capture shows repeatable write→notify temporal ordering (same handle/payload across app sessions); notifications resume after every such write.
- Kill: Capture shows DATA notifications with no preceding write after subscription, or the app displays live 'NOW' values with zero ATT writes after subscribe (then live values come from elsewhere — see H3).

**H2 — ACTIVATE 0x02 is overloaded: first write arms sensing, subsequent writes are keep-alives.**
- Mechanism: `0x02` is not "keep-alive only"; the first write after connect/auth switches the sensor into measuring mode, and the periodic ~5 s writes merely hold the link. `[SPECULATION]`
- Prediction: Capture shows the app writing `0x02` once shortly after subscribe, then switching to periodic `0x02` writes; notifications begin after the first `0x02`. R1–R3 wrote `0x02` repeatedly and saw nothing — either because sensing needs additional conditions (motion/airflow) or because `0x02` alone is insufficient.
- Confirm: Capture: first `0x02` write → notifications start within a bounded window; later `0x02` writes coincide with continued streaming.
- Kill: Capture shows notifications while the app never writes `0x02`, or `0x02` writes with zero notifications across multiple app sessions.

**H3 — Live 'NOW' values are polled via GATT reads, not delivered by DATA notifications.**
- Mechanism: The app reads a characteristic (possibly Battery `0x2A19`, or a sensor value char in an undocumented service) periodically and renders 'NOW' from read responses; DATA subscription may be incidental or unused. `[SPECULATION]`
- Prediction: Capture shows repeated ATT Read Request/Response pairs (opcodes 0x04/0x05) on some handle during the live phase, and either no DATA CCCD enable (`01 00` write to the DATA CCCD handle) or subscription only after the first reads.
- Confirm: Read→response cadence matches the UI update rate; notification count near zero while 'NOW' is displayed.
- Kill: Capture shows DATA CCCD enabled with a stream of Handle Value Notifications preceding/while 'NOW' updates appear, and no polling reads.

**H4 — The device emits DATA only while measuring (motion/airflow/threshold); our unattended captures were idle.**
- Mechanism: Stream is event-driven or gated on an active measurement; no motion/airflow during R1–R3 ⇒ silence. `[SPECULATION]`
- Prediction: A capture taken while the device is handled / air is blown near it shows notifications; captures while the device is still show none (consistent with R1–R3).
- Confirm: App-session capture (device handled by user) shows notifications; still-device captures stay silent.
- Kill: App-session capture shows zero notifications while the app displays live 'NOW' values (then H1 alternative trigger or H3 applies).

### Group 2 — History download (unblock R3/R4)

**H5 — `FETCH_HISTORY 01 05 00` requires a preceding arming/wake/measure sequence.**
- Mechanism: The command write is accepted (R3) but the device only emits history notifications after an arming step (e.g., ACTIVATE, alt byte `0x01`/`0x03`, or a write to service 03/04/05) or while actively measuring. `[SPECULATION]`
- Prediction: Capture shows a specific write sequence before `01 05 00`, then notifications; R3's silence is because we sent `01 05 00` with no arming.
- Confirm: Capture: arming write(s) → `01 05 00` write → notification burst. Replaying exactly that sequence (via the C1 replay backend against a fixture built from the capture) reproduces notifications.
- Kill: Capture shows `01 05 00` immediately after subscribe/auth with nothing else, yet zero notifications — then missing arming is not the cause (look at H6–H8 or device state).

**H6 — The download begins with a size/count-announcement notification, then chunked bulk transfer, then an end marker.**
- Mechanism: First DATA notification carries total record count / byte range / time range; subsequent notifications carry chunks; a final short/distinct packet terminates. `[SPECULATION]` (matches the mission seed "look for a size-announcement notification before bulk transfer")
- Prediction: After `01 05 00`, a small first notification (e.g., 4–16 bytes) with a plausible count/range arrives first, followed by a burst of larger notifications whose total bytes ≈ count × record size, ending with a distinct final packet (count=0, zero-length, or marker payload) before bounded silence/disconnect.
- Confirm: First notification payload parses as count/range/time; sum of burst payloads matches the announced count; final packet is structurally distinct; silence after it is bounded (no late stragglers).
- Kill: Notifications begin immediately with bulk-sized payloads and no announcement; or transfer ends with unbounded silence and no distinct final packet (then H6 false, H8 false).

**H7 — ATT MTU is small (~23 bytes ⇒ ≤20-byte notification payloads); history arrives in chunks requiring reassembly.**
- Mechanism: Default ATT MTU (23) or no MTU exchange in the app session; notification payloads capped at MTU−3 = 20 bytes.
- Prediction: All notification payloads in the capture are ≤20 bytes; total history spans many notifications; `btatt` MTU exchange (opcodes 0x02/0x03) is absent or negotiates a small MTU.
- Confirm: `btatt` dissection shows every Handle Value Notification ≤20 bytes payload and no larger MTU negotiated.
- Kill: Any notification payload >20 bytes appears (MTU negotiated higher, e.g. 247) — reassembly may still be needed for multi-packet records, but it is not MTU-bound at 23.

**H8 — The download ends with a distinct end marker (count=0 / zero-length / special payload), not unbounded silence.**
- Mechanism: Termination is explicit so the client knows the download is complete.
- Prediction: The last DATA notification before silence has a structurally distinct payload (length 0, count 0, or marker byte) and silence afterward is bounded (no notifications after it until disconnect).
- Confirm: Final packet distinct; zero notifications after it until disconnect.
- Kill: Capture ends with unbounded silence after the last bulk chunk and no special packet — then the client must use a timeout (C2 design); H8 false.

**H9 — `FETCH_HISTORY` arguments `01 05 00` encode range/count/time.**
- Mechanism: The 3-byte payload is not a fixed opcode but e.g. [start index, count, timeframe]. `01 05 00` in our R3 run may mean something specific. `[SPECULATION]`
- Prediction: Capture shows the app sending different 3-byte payloads for different history requests, and payload values correlate with notification volume/range.
- Confirm: Multiple FETCH_HISTORY-like writes with varying payloads; larger/more-recent requests produce more notifications.
- Kill: App sends exactly `01 05 00` every time regardless of requested range — args are fixed or unused (H9 false).

### Group 3 — Auth and session

**H10 — AUTH_KEY is static/factory (same 8 bytes on every unit; accepted with `response=True`).**
- Mechanism: Hardcoded factory key. Partially evidenced: accepted once on our device.
- Prediction: Capture shows the same 8 bytes `a5 97 14 69 30 b0 13 03` written to the AUTH handle in the app session; write accepted (Write Response 0x0d follows).
- Confirm: Capture AUTH write bytes equal `a5 97 …`; a Write Response follows.
- Kill: Capture shows different bytes per session/device, or the write is rejected (ATT Error Response) — then the key is dynamic or bond-specific.
- Trace: `src/flow_bt/constants.py` is a code constant only (not device evidence); `tests/fixtures/gatt_table.hex` + `docs/research/gatt-dump.md` §3 show one acceptance.

**H11 — AUTH is session-only: the app re-writes AUTH_KEY on every reconnect.**
- Mechanism: Device clears auth state on disconnect; app must re-authenticate before commands work.
- Prediction: Capture across a disconnect/reconnect shows an AUTH write after each connect, before any COMMAND/DATA traffic.
- Confirm: AUTH write present at the start of every connected session in the capture.
- Kill: App connects and sends COMMAND/DATA traffic without any AUTH write after the first session — auth persists or is unnecessary.

**H12 — The AUTH write itself enables DATA notifications (no auth ⇒ silent DATA char).**
- Mechanism: Notifications are gated on successful auth; R1–R3 subscribed and authenticated but ordering or an additional step may matter. `[SPECULATION]`
- Prediction: Capture shows notifications begin only after the AUTH write is accepted (Write Response 0x0d).
- Confirm: In every capture session, notify traffic starts after AUTH Write Response; no notifications before auth.
- Kill: Notifications (in any future capture) appear before auth, or auth is never written yet notifications flow — H12 false.

### Group 4 — Extra services and deletion semantics

**H13 — The real live/history stream rides on service `30390300`/`30390400`/`30390500`, not on DATA `…0102`.**
- Mechanism: DATA `…0102` (handle 39) may be secondary or unused; the undocumented notify characteristics (handles 65/68/71/74 per `gatt_table.hex`) carry the actual stream. `[SPECULATION]`
- Prediction: Capture shows CCCD enable writes (`01 00`) and Handle Value Notifications on handles in the 45–74 range, not handle 39/41.
- Confirm: Notification traffic on one of the undocumented handles during live/history phases; silence on handle 39.
- Kill: All app notification traffic is on handle 39 (DATA) with CCCD at 41 — H13 false; our silence is not a wrong-characteristic issue.

**H14 — [FORBIDDEN to experiment] The app acks or deletes on-device history after download; deletion semantics unknown.**
- Mechanism: After the last history chunk, the app may write a delete/ack command so the device frees storage. Not evidenced anywhere; on-device history is treated as irreplaceable. `[SPECULATION]`
- Prediction: Capture shows a write after the final history notification whose timing/payload matches an ack or delete.
- Confirm: Post-download write exists in the capture.
- Kill: No post-download write; history persists across app downloads in the capture.
- Gate: H14 may only be *observed* in the HCI capture. No PC-client experiment may issue delete/ack-like writes until the capture proves semantics (Section C).

## 3. Section B — Capture-analysis checklist (Wireshark)

Open the forthcoming btsnoop/pcap in `docs/fixtures/` (filename TBD — do not hardcode; match `*app*`, `*btsnoop*`, or `*.pcap`). Recommended columns: Frame time, Source, Destination, BTATT Opcode, Handle, Value.

### 3.1 Concrete display filters
- `btatt` — all Attribute Protocol traffic (connect, MTU exchange, reads, writes, notifications).
- `btatt.opcode == 0x02` — MTU Request; `btatt.opcode == 0x03` — MTU Response (check negotiated MTU; see H7).
- `btatt.opcode == 0x04` / `btatt.opcode == 0x05` — Read Request / Read Response (polling candidate for H3).
- `btatt.opcode == 0x0c` — Write Request (expects Write Response 0x0d; AUTH and COMMAND writes typically use this).
- `btatt.opcode == 0x12` — Write Command (no response; CCCD subscription writes typically use this).
- `btatt.opcode == 0x1b` — Handle Value Notification (DATA notifications — the stream we need).
- `btatt.opcode == 0x1d` — Handle Value Indication (COMMAND supports indicate; check whether the app uses indications instead of notifications).
- `btatt.handle == 0x0020` (handle 32, Battery), `0x0024` (36, COMMAND), `0x0026` (38, COMMAND CCCD), `0x0027` (39, DATA), `0x0029` (41, DATA CCCD), `0x002b` (43, AUTH) — **substitute handles from this capture**; `gatt_table.hex` values are session-specific, not portable.
- Undocumented services: handles 45–74 (`0x002d`–`0x004a`) — check for writes/notifications there (H13).
- `btl2cap.cid == 4` — ATT over L2CAP (optional scoping).

> Note on opcodes: the mission's scratch example `btatt.opcode == 0x52` for writes does **not** correspond to a canonical Bluetooth SIG ATT opcode (ATT opcodes range 0x01–0x1e). Canonical values: Write Request `0x0c`, Write Command `0x12`, Handle Value Notification `0x1b`, MTU Request `0x02`, MTU Response `0x03`. Verify against your Wireshark build's `btatt` dissector before relying on any numeric filter.

### 3.2 Analysis order — what to look for
1. **Connect & pairing:** MTU exchange (0x02/0x03) at session start; any pairing/bonding traffic (R5 concern: is bonding required?).
2. **AUTH write:** write to AUTH handle (43 in `gatt_table.hex`) with 8-byte payload; expect Write Response 0x0d. Compare bytes against `a5 97 14 69 30 b0 13 03` in `src/flow_bt/constants.py` (H10).
3. **Subscription:** Write Command `01 00` to the DATA CCCD handle (41 in `gatt_table.hex`) — confirm the app enables notifications before commanding (R1–R3 did this; check the app does too).
4. **First trigger write:** first ATT write after subscribe/auth and its payload — look for range/count/time-like values (small integers, monotonically increasing fields, plausible timestamps) — candidate start-sensing command (H1/H2/H5/H9).
5. **Size announcement:** small first DATA notification before any burst — test whether its payload parses as count/range/time (H6).
6. **Bulk burst:** notification sizes and inter-notification gaps; are payloads ≤20 bytes (MTU 23, H7) or larger? Total bytes vs announced count (H6).
7. **Termination:** distinct final packet vs unbounded silence (H8); does the link stay up or disconnect after download?
8. **Extra services:** any writes/notifications on handles 45–74 during live or history phases (H13).
9. **Reconnect behavior:** does the app re-write AUTH on reconnect (H11)?
10. **Timing:** inter-notification intervals; silence duration before/after download.

### 3.3 Decision rule for unblocking
- If the capture shows **any** DATA notifications → R3 is unblocked: proceed to R4 (record layout) using captured frames; the C1 replay backend already exists for fixture-driven development.
- If the capture shows **zero** notifications even while the app displays live 'NOW' values → live values come from reads (H3) or undocumented characteristics (H13); re-scope R2 before R3.

## 4. Section C — Experiment matrix for the PC client (risk-ordered)

**Core assumption (non-negotiable):** on-device history is irreplaceable. No experiment may issue a command that could cause the device to delete or ack history data until the HCI capture proves the deletion semantics (H14). FORBIDDEN commands stay FORBIDDEN regardless of how harmless they seem.

| ID | Risk tier | Experiment | PC-client action | Risk | What it proves | Gate to proceed |
|----|-----------|------------|------------------|------|----------------|-----------------|
| E0 | 0 (observe, read-only) | Passive capture analysis only | No client interaction; inspect HCI capture | None | Ground truth for all hypotheses | None — start here |
| E1 | 1 (subscribe/read only) | Subscribe + standard reads | Write `01 00` to DATA CCCD (handle remapped from capture); read Battery `0x2A19`; read Device Name/Appearance | None (no state-changing writes) | Notification path works; link stays up | E0 shows the app subscribes similarly, or capture unavailable |
| E2 | 2 (command write, verified safe) | ACTIVATE `0x02` keep-alive every 5 s, `response=True` | Periodic `0x02` writes to COMMAND | Low — accepted repeatedly on our device, link stayed up (R1/R2) | Keep-alive mechanics | E1 stable link |
| E3 | 2 | Alternate command bytes `0x01` / `0x03` | Single writes to COMMAND | Low — accepted, no observable effect (R2) | Whether alt bytes do anything | E2 stable |
| E4 | 3 — **FORBIDDEN** | `FETCH_HISTORY 01 05 00` | Write `01 05 00` to COMMAND | Write accepted on our device (R3) but deletion/ack semantics unknown; could cause device to delete or ack history | Whether history download produces notifications | **FORBIDDEN until the HCI capture shows what the official app does after download and whether history persists** |
| E5 | 3 — **FORBIDDEN** | Undocumented-service writes | Any write to `30390300`/`30390400`/`30390500` characteristics | Unknown state machine; could erase history or reset device | Purpose of extra services | FORBIDDEN until capture proves these writes are safe |
| E6 | 3 — **FORBIDDEN** | Delete/ack-like or repeated download | Any payload resembling delete/ack; repeat `FETCH_HISTORY` | High — potential history loss | Deletion semantics | FORBIDDEN until capture proves semantics; never repeat on hardware without capture evidence |

**GO/NO-GO rule:** Proceed to E4 only after the HCI capture exists in `docs/fixtures/` and Section B analysis shows (a) the official app's post-download write (if any), and (b) that history survives a download in the capture. If the capture cannot be taken, E4–E6 remain FORBIDDEN and R3 stays blocked — do not "try it once to see".

## 5. Section D — Unverified assumptions inherited from `constants.py`

`src/flow_bt/constants.py` mixes device-verified facts with untested assumptions. "Verified?" refers to device-observed evidence, not the mere presence of a constant in code.

| # | Assumption | Verified? | File trace | Evidence that would falsify |
|---|------------|-----------|------------|-----------------------------|
| D1 | `AUTH_KEY = a5 97 14 69 30 b0 13 03` is correct/usable | Partially (accepted once) | `tests/fixtures/gatt_table.hex` §3; `docs/research/gatt-dump.md` §3 | Rejected on this device after reconnect; or different bytes accepted on another unit (H10) |
| D2 | AUTH_KEY is static / device-independent | **Unverified** | `constants.py` (code constant only) | Capture shows per-session or per-device bytes (H10) |
| D3 | `CMD_ACTIVATE = 0x02` is a keep-alive only | Writes accepted; purpose unverified | `tests/fixtures/gatt_table.hex` §4; `live_*.hex` (zero notifications despite 0x02) | App streams without any 0x02 write; or first 0x02 write starts measurements (H2) |
| D4 | `CMD_FETCH_HISTORY = 01 05 00` triggers a download | Write accepted; effect unverified | `tests/fixtures/history_20261105_144752Z.hex`; `docs/research/history-download.md` §2 | Notification burst after `01 05 00` under any condition (then it works under conditions we didn't test) |
| D5 | `FETCH_HISTORY` args `01 05 00` are fixed / unused | **Unverified** | `constants.py` | Capture shows varying 3-byte payloads for different ranges (H9) |
| D6 | `LIVE_DATA_PACKET_SIZE = 20` matches real hardware | **Superseded** — real hardware uses 7-byte packets `01 02 00 XX XX 00 00` (uint16 LE PM2.5*1000 at offset 3); 20-byte float32 format only seen in synthetic fixtures | `docs/research/protocol-hypotheses.md` G14/G15; `research/captures/logs/live_*.log`; `live-polish-20261109_161436Z.log` | Future real hardware uses a different live-packet format |
| D7 | PM2.5 = float32 LE at offset 8 of live packet | **Superseded** — real hardware encodes PM2.5 as uint16 LE at offset 3 / 1000 in 7-byte packets; float32 at offset 8 is synthetic-only | `docs/research/protocol-hypotheses.md` G14; `src/flow_bt/protocol.py` `decode_live_pm_value` (handles both 7- and 20-byte) | Future real hardware uses a different encoding |
| D8 | UUID_AUTH/COMMAND/DATA mapping is correct | Verified against GATT dump | `tests/fixtures/gatt_table.hex`; `docs/research/gatt-dump.md` §2 | Capture shows app using different characteristics |
| D9 | Battery `0x2A19` standard handling | Verified (read works, plausible value) | `tests/fixtures/live_*.hex` battery read | None needed — largely confirmed |
| D10 | Keep-alive every 5 s is required | Working, not required | `docs/research/gatt-dump.md` §4 | Device streams without keep-alive; or stays silent with it |
| D11 | No pairing/bonding required | **Untested** (R5 todo) | — | Capture shows pairing; or reconnect fails without bond |
| D12 | `write_gatt_char(..., response=True)` is required for auth | Accepted once with response=True | `docs/research/gatt-dump.md` §3; R1 reviewer finding #1 (fallback to response=False still returns True) | `response=False` sufficient, or auth rejected after reconnect |
| D13 | Handle numbers stable (COMMAND 36, DATA 39, AUTH 43) | Verified for this session only | `tests/fixtures/gatt_table.hex` | Handles differ on this device after reconnect/bond, or on another unit (R2 reviewer finding #3) |

## 6. UNKNOWNs carried forward (do not guess)
- Why R1–R3 saw zero DATA notifications under `01 05 00` — RESOLVED: the history trigger is `0x06` written to COMMAND 0x0025; `01 05 00` produces no DATA notifications (capture-analysis-2.md §5). Record content/format remains to be parsed (R4/C3).
- MTU/chunking: largest single notification observed = 252 bytes incl. (capture-analysis-2.md §5); framing, end marker, record boundaries, record size, total bytes still unknown — R4/C3.
- AUTH is per-session/per-connection: session 2 re-wrote a different 8-byte AUTH value to handle 0x002C (capture-analysis-2.md §3). AUTH persistence across reconnect/bond for an unbound device remains untested (R5).
- Semantics of alternate commands `0x01`/`0x03` — accepted, no effect (R2); purpose unknown.
- Purpose of services `30390300`/`30390400`/`30390500` — H13.
- Deletion/ack semantics after history download — capture shows NO delete/ack write in either session; FORBIDDEN rule STAYS; deletion semantics not proven (capture-analysis-2.md §6).
- nRF Connect / Android HCI snoop cross-check — not performed; headless environment (R1/R2/R3).

## 7. Evidence index (files on disk)
- `tests/fixtures/gatt_table.hex` — R1 GATT dump + empty notifications (0 notifications)
- `tests/fixtures/live_20261105_142516Z.hex` — R2 session 1 (0 notifications)
- `tests/fixtures/live_20261105_142628Z.hex` — R2 session 2 (0 notifications)
- `tests/fixtures/history_20261105_144752Z.hex` — R3 `FETCH_HISTORY` capture (0 notifications; 1 command write)
- `tests/fixtures/synthetic_live.hex` — SYNTHETIC test data only (fictitious `AA:BB:CC:DD:EE:FF`), not protocol ground truth
- `docs/research/gatt-dump.md`, `docs/research/live-stream.md`, `docs/research/history-download.md` — R1–R3 findings
- `docs/handoffs/R1.md`, `docs/handoffs/R2.md`, `docs/handoffs/R3.md` — handoffs with review notes
- `src/flow_bt/constants.py`, `src/flow_bt/protocol.py`, `src/flow_bt/client.py` — current implementation
- `tests/fixtures/` — replay fixtures (one notification per line, hex); HCI capture landed at `research/captures/plume_app_full_20261109.btsnoop` (~3231 records, gitignored, never committed)
- `docs/research/capture-analysis-2.md` — full capture analysis (direction, AUTH, session reconstruction, history, termination, spec)
- `docs/handoffs/capture-analysis-2.md` — handoff for Reviewer/PM

## Review gate
This document is analysis/planning only: no `src/` or `tests/` changes, no hardware interaction. Reviewer checklist: (1) every "verified" claim cites a file on disk above; (2) every hypothesis states both confirm and kill evidence; (3) all speculation is labeled `[SPECULATION]`; (4) FORBIDDEN commands in Section C remain forbidden until the capture proves deletion semantics; (5) no fabricated capture data, fixtures, or filenames.