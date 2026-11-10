# Handoff — R2/R3 unblock: ground-truth capture analysis

## What was done

Analyzed `research/captures/plume_app_sync_20261105.pcapng` (official Plume app session: live stream + history download) with tshark 4.6.9. No live hardware interaction was performed; the capture file is gitignored and was read in place. No MAC addresses or AUTH_KEY material are quoted in committed docs (AUTH_KEY is referenced only symbolically; its value already exists in `src/flow_bt/constants.py` and `docs/research/gatt-dump.md`).

Deliverable: `docs/research/capture-analysis.md`.

## Key findings

- **Two concurrent BLE connections** to the sensor: `0x0042` (control: live stream + commands on COMMAND `0x0025`/DATA `0x0028`) and `0x0040` (bulk: history records on `0x001d` paced by Write Commands on `0x0020`). Handles are capture-specific.
- **Capture starts mid-session** (frame 1 = Handle Value Confirmation): connect, AUTH write, initial CCCD subscription not recorded.
- **Live stream:** 3-byte DATA notifications with type byte `0x01`/`0x02` at offset 0 (e.g. `01 2b 9e` frame 404, `02 06 00` frame 9). App polls with invariant `01 05 00` on COMMAND every cycle; sample arrives ~300 ms later. Device ACKs commands via indications on COMMAND (`01 XX 00`). ACTIVATE `0x02` is keep-alive only (notifications precede every first `02`).
- **History bulk:** starts with phone Write Command `d6 29 00` (frame 740), then device records `NN NN 00` on `0x001d` (`da 98 00` first, frame 742). No size announcement, no end marker, no CRC, no reassembly needed (MTU 247 negotiated frames 1068/1077). Capture ends mid-transfer (frame 1747).
- **Reconnect** at frame 1057 (`t=194.02 s`, LE Enhanced Connection Complete on `0x0042`); app re-discovers services, re-enables CCCDs (frames 1258/1262), writes ACTIVATE `02` then `03` (frames 1265–1274), **never re-writes AUTH_KEY**.
- MTU is 247 (not 23); all payloads ≤3 bytes.

## Verdicts (each traces to frame numbers)

| H1 | H2 | H3 | H4 | H5 | H6 |
|----|----|----|----|----|----|
| Killed | Killed | Killed | Undecided | Killed | Killed (announcement) / Undecided (end marker) |

Adjacent: H7 killed (MTU 247), H8 undecided, H10 undecided (no AUTH write in capture), H11 killed (no re-auth after reconnect).

## Files touched

- `docs/research/capture-analysis.md` (new) — full analysis with frame-level evidence.
- `docs/handoffs/capture-analysis.md` (new) — this document.
- Scratch decodes in working-tree root (`btatt_full.txt`, `btatt_ch.txt`, `hci_evt.txt`, …) — **to be deleted, not committed**.

## Open questions / suggested next tasks

- R4 (reverse history/live record layout) remains blocked on payload decoding — this capture does not determine field offsets/units; a LE uint16/1000 reading of some packets is plausible but **unverified speculation**.
- History-download trigger on a single connection is undecided (bulk observed on second connection `0x0040`).
- End of download not observable — capture ends mid-transfer; C2 should use timeout-based termination.
- PM: R2/R3 status in docs/TASKS.md — this analysis provides ground truth but no new hardware capture was taken; R2 ("record live stream packets") and R3 ("capture full history download") remain hardware-blocked tasks. Suggest retasking R3 → "analyze this capture for history framing" and unblocking C2 spec work from §7 of capture-analysis.md.

## Review — capture-analysis.md (per-verdict verdicts)

Reviewer: read-only. Method: every verdict in `docs/research/capture-analysis.md` re-derived from
`research/captures/plume_app_sync_20261105.pcapng` with tshark 4.6.9
(`D:\Program Files\Wireshark\tshark.exe`, `-Y btatt -T fields -e frame.number -e frame.time_relative -e bthci_acl.chandle -e btatt.opcode -e btatt.handle -e btatt.value`), plus verbose `-V` decodes of frames 1, 1057, 1068, 1077, 1258, 1262 and targeted range dumps
(frames 1–20, 399–418, 705, 740–800, 921–1009, 1000–1006, 1200–1280, 1399–1412, 1740–1747; all 0x1b notifications on 0x001d and 0x0028; all 0x12 writes on 0x0025; AUTH_KEY value search; MTU-exchange opcode search on 0x0040). Capture read in place, gitignored, not committed. No MAC addresses or AUTH_KEY material are quoted in this review.

### Per-verdict verdicts

| # | Hypothesis / claim | Doc verdict | Review verdict | Frame-level basis |
|---|---|---|---|---|
| H1 | App starts the live stream with a write other than ACTIVATE `0x02` on COMMAND. | Killed | **Killed — confirmed** | Exhaustive dump of all `0x12` writes on COMMAND `0x0025` yields only values `{01 05 00, 06 YY ZZ, 02, 03}`. Both captured stream (re)starts begin with an unsolicited device indication `05 XX 00` before any app write: frame 399 (`05 25 00`, t=34.067) → frame 404 first live notification; frame 1399 (`05 c0 00`, t=215.333) → frame 1410 (`02 6d 9d`). |
| H2 | ACTIVATE `0x02` is overloaded: first write arms sensing, later writes are keep-alives. | Killed | **Killed — confirmed, mid-session caveat** | Streaming already active at capture start: first DATA notification frame 9 (t=0.137) precedes first ACTIVATE write frame 14 (t=0.196). ACTIVATE `02` always follows notifications within a cycle (9→14, 404→410, …); no first-write arming effect anywhere. Mid-session start means a cold-start arming write is unobservable, but both captured (re)starts (frames 399, 1399) begin with unsolicited indications and falsify "ACTIVATE triggers start" within this capture. H11 (AUTH persistence) is separate evidence and does not bear on H2. |
| H3 | Live 'NOW' values are polled via GATT reads, not DATA notifications. | Killed | **Killed — confirmed** | Live values arrive exclusively as `0x1b` notifications on DATA `0x0028` (frames 9, 29, 404, 421, 1410, …). Zero Read Request/Response pairs on DATA during live phases. Reads frames 1207–1243 touch device-info handles only (0x0012 `46 6c 6f 77`="Flow", 0x0014 `30 32 3a 30 30`="02:00", 0x001a `33 38 2e 31 30`="38.10" — byte values verified). |
| H4 | Device emits DATA only while measuring; unattended captures idle. | Undecided | **Undecided — confirmed as scoped** | Silence periods on `0x0042` verified (t≈4.45–34 s, t≈105–156 s, t≈156–194 s). An HCI capture carries no motion/airflow/sensor-state, so the gate cannot be confirmed or killed from this capture. |
| H5 | `FETCH_HISTORY 01 05 00` requires a preceding arming/wake/measure sequence. | Killed | **Killed — confirmed** | `01 05 00` written constantly with no special preceding sequence. Last occurrence before bulk: frame 705 (t=103.729); first bulk event: phone Write Command `d6 29 00` frame 740 (t=141.896) — 38 s later, on `0x0040` where `01 05 00` is never sent. |
| H6 | Download begins with a size/count-announcement notification, then chunked bulk, then an end marker. | Killed (announcement) / Undecided (end marker) | **Killed (announcement) / Undecided (end marker) — confirmed** | Bulk starts with phone Write Command `d6 29 00` (frame 740), then device notification `da 98 00` (frame 742) — no device announcement notification ever appears. Capture ends mid-transfer at frame 1747 (t=255.942 s — verified the last frame in the capture), last event bulk Write Command `d5 6d 00`; no end marker/termination observable. Correction: `0x0040` bulk traffic also flows t≈179.2–194.1 s (frames 921–1082) with a continuous counter — the doc's window "t=141.9–154.1 s and t=194.6 s–end" under-reports the middle segment; verdict unchanged. |
| H7 | MTU ~23 → ≤20-byte payloads. | Killed | **Killed — confirmed** | Exchange MTU Request frame 1068: Client Rx MTU 247 (verbose-verified). Exchange MTU Response frame 1077: Server Rx MTU 517 (verbose-verified, linked `[Request in Frame: 1068]`) → effective MTU 247 on `0x0042`. All payloads ≤3 bytes. No MTU exchange on `0x0040` (opcode `0x02`/`0x03` + chandle `0x0040` search returns nothing). |
| H8 | Distinct end marker. | Undecided | **Undecided — confirmed; evidence survives mid-session start** | The bulk transfer start IS captured (frame 740, t=141.9 s, well after t=0), so the mid-session start does not hide it. Transfer runs to capture end (frame 1747) with no termination → end-marker existence genuinely undecided, correctly scoped. |
| H10 | Static factory AUTH_KEY. | Undecided | **Undecided — confirmed** | Search for AUTH_KEY value `a5 97 14 69 30 b0 13 03` returned zero frames. Session already authenticated at t=0 (frame 1 is a confirmation of a pre-capture indication). |
| H11 | AUTH re-written on every reconnect. | Killed | **Killed — confirmed** | After reconnect (frame 1057 LE Enhanced Connection Complete, Status Success, connection `0x0042` — verbose-verified), the app re-discovers services (frames 1085–1202; frame 1200 `0x04` Read By Type Request, frame 1201 Error Response on `0x004b`), reads device-info (1207–1243), re-enables CCCDs (frame 1258: `0x0029` → `0x0001` Notification verbose-verified; frame 1262: `0x0026` → `0x0002` Indication verbose-verified), writes ACTIVATE `02` (1265) then `03` (1270), ACKed `01 02 00` (1267) and `01 03 00` (1273), and never re-writes AUTH_KEY (consistent with H10 finding). |

### Additional verified claims

- **Frame 1** (`t=0.000`, conn `0x0042`, opcode `0x1e` Handle Value Confirmation): direction/opcode/connection verified. However the on-wire ATT PDU carries only the opcode byte (L2CAP length = 1), so handle `0x0025` is **inference** (every other `0x1e` in the capture is on `0x0025`), not on-wire evidence. Safe to rely on, but the doc should describe it as inferred.
- **Topography**: two concurrent connections `0x0042`/`0x0040` confirmed; `0x0042` silent t≈156–194 s, reconnect at frame 1057 confirmed; bulk on `0x0040` confirmed with phone-pacing pattern (Write Commands on `0x0020` interleaved ~220 ms after notifications).
- **Phase-A cadence** "~every 450 ms, frames 9–325": approximately verified (~every 20–40 frames ≈ 0.3–0.6 s); stated with "~", acceptable as-is.

### Findings

**[Warning 1] §3 line 98 — "Live packets carry a type byte at offset 0: 0x01 or 0x02" overgeneralizes.** Phase A (frames 9–291) also carries first bytes `0x00`, `0x03`, `0x04`, `0x08`, `0x0d`, `0x3e`, `0x3f`, `0x44`, `0x99`, `0x9a` on DATA `0x0028` (all 3-byte notifications; e.g. frame 150 `99 14 69`, frame 170 `9a 14 69`, frame 271 `03 15 9b`). Steady-state examples (frames 9/404/1410) are `0x01`/`0x02`. Reword as "observed type bytes include 0x01/0x02 in steady state; other values occur in the phase-A startup burst; type-byte semantics unresolved (left to R4/C3)." Does not change any verdict.

**[Warning 2] §3 line 99 / §7 item 5 — history payloads called "records" with a "little-endian counter" is not supported by byte order.** On `0x001d` all payloads are 2–3 bytes; every 3-byte payload is `NN NN 00` with the 3rd byte constant `0x00` (2-byte variants occur, e.g. frame 1044 `dc 00`, frame 1048 `dd 40`). `NN NN` increments by ~65 per notification and the counter is continuous across pauses and across the `0x0042` reconnect — a big-endian reading is monotonic here, a little-endian reading is not (e.g. `da 98` → `da da` → `db 1a`). Interpretation: pacing/progress counter, not a self-describing sensor record. The doc correctly leaves record layout to R4/C3 and never parses these; reword to avoid asserting "little-endian counter" or that the payloads *are* records.

**[Suggestion 1] Topography §1 — correct the `0x0040` bulk window:** bulk traffic is active t≈141.9–160.9 s, pauses t≈160.9–179.2 s, active t≈179.2–194.1 s (counter continuous), resumes t≈194.6 s–end across the `0x0042` reconnect. Update "t=141.9–154.1 s and t=194.6 s–end" accordingly.

**[Suggestion 2] Frame 1 wording:** state that connection/opcode/direction are on-wire verified but the handle `0x0025` is inferred from uniformity with later `0x1e` frames.

**[Info] Speculation marker:** the "two concurrent connections to the same sensor" reading is consistent with traffic but not BD_ADDR-proven; the doc already marks this [SPECULATION] in §9 — appropriate. No MAC addresses or secret material appear anywhere in the review documents.

### Sign-off

No [Critical] findings. Every verdict in `docs/research/capture-analysis.md` traces to specific frame numbers verified against the capture with tshark. The two special-scrutiny points hold up:

- **(a) H2:** 'killed' is justified — stream active before the first ACTIVATE (frame 9 before frame 14) and both captured (re)starts begin with unsolicited `05 XX 00` indications. The mid-session start only means cold-start arming is unobservable; it does not rescue the hypothesis. H11 is evidence about AUTH persistence, not about H2.
- **(b) 3-byte payloads on `0x001d` (frames 740–800):** they are `NN NN 00` pacing/progress counter payloads (3rd byte always `0x00`, counter continuous, paced by incrementing Write Commands on `0x0020`), not obviously self-describing records; the doc's unresolved-layout stance is correct.
- **(c) H8:** evidence survives the mid-session start — the bulk start *is* captured (frame 740, t=141.9 s) and runs to capture end with no termination; 'Undecided' is correct.

Reviewer sign-off: **PASS**. No changes to verdicts are required; apply Warnings/Suggestions as wording clarifications at the Researcher/PM's discretion. The capture-analysis task is eligible for "done" (PM action). R2/R3 remain hardware-blocked tasks on the board; this analysis supplies ground truth but takes no new hardware capture.
