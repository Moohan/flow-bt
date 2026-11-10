# Research — Ground-truth analysis of the official app capture (R2/R3 unblock)

**Mission:** R2/R3 unblock — analyze `research/captures/plume_app_sync_20261105.pcapng`, a Wireshark capture of a full official Plume app session (live stream + complete history download).  
**Role:** Researcher. **Status:** complete — findings below; handoff at `docs/handoffs/capture-analysis.md`.

## Scope and rules

- No live hardware interaction in this task. All claims are derived from the capture file only.
- The capture path (`research/captures/*.pcapng`) is gitignored: it is **never** copied into committed folders, and no device MAC / phone BT address is quoted anywhere in this document (placeholder `<device_address>` used instead).
- All frame numbers, opcodes, handles, values and timestamps below are taken verbatim from the capture via tshark (see "Method"). Every hypothesis verdict traces to specific frame numbers.
- Handle numbers below are **this capture only**. Per the R1/R2 reviewer findings, handles can differ between sessions/adapters/units; any code must discover characteristics by UUID and never hardcode handles.

## Method

tshark (Wireshark 4.6.9, `D:\Program Files\Wireshark\tshark.exe`) over the Linux H4/HCI capture:

```
tshark -r research/captures/plume_app_sync_20261105.pcapng -Y btatt \
  -T fields -e frame.number -e frame.time_relative -e bthci_acl.chandle \
  -e btatt.opcode -e btatt.handle -e btatt.value
```

ATT opcode meaning as decoded by this tshark build (verified by verbose dissection of representative frames):

| Opcode | Meaning | Direction |
|--------|---------|-----------|
| 0x12 | ATT Write Request | phone → device |
| 0x13 | ATT Write Response | device → phone |
| 0x1b | ATT Handle Value Notification | device → phone |
| 0x1d | ATT Handle Value Indication | device → phone |
| 0x1e | ATT Handle Value Confirmation | phone → device |
| 0x52 | ATT Write Command (write without response) | phone → device |
| 0x0a/0x0b | Read Request / Read Response | phone → device / device → phone |
| 0x08/0x09 | Read By Type Request / Response | phone → device / device → phone |
| 0x10 | Read By Group Type Request | phone → device |
| 0x01 | Error Response | device → phone |
| 0x02/0x03 | Exchange MTU Request / Response | phone → device / device → phone |
| 0x05 | Find Information Response | device → phone |

Direction is inferred from opcode semantics (write requests and confirmations are client→server; notifications/indications/responses are server→client) and was cross-checked against the HCI "Point-to-Point Direction" field on sampled frames.

Scratch decodes produced during this task (`btatt_full.txt`, `btatt_ch.txt`, `hci_evt.txt`, …) live only in the working tree root; they are **not** committed fixtures.

## 1. Capture topography

- Capture window: `2026-11-05 15:17:44` UTC → `+255.94 s` (~256 s total).
- **Two concurrent BLE connections to the sensor are present**, distinguished by HCI connection handle `bthci_acl.chandle`:
  - `0x0042` — the "control" connection: carries all COMMAND-channel traffic (writes to `0x0025`, indications on `0x0025`, confirmations on `0x0025`) and live-stream DATA notifications (`0x0028`). Active `t=0` → `t≈155.9 s`, silent `t≈156–194 s`, reconnects at `t=194.02 s`, then active again with sporadic traffic to the end.
  - `0x0040` — the "bulk" connection: carries slow 3-byte telemetry on `0x0018`/`0x001d` (`t=4.08`–`154.1 s`) and the high-speed history bulk transfer (`0x52` writes on `0x0020`, `0x1b` notifications on `0x001d`, `t=141.9`–`154.1 s` and `t=194.6 s`–end).
- **The capture starts mid-session.** Frame 1 (`t=0.000`) is a Handle Value Confirmation (0x1e) on `0x0025` — an indication was already in flight. There are **no** connection, authentication, subscription, or pairing frames in the capture: connect → AUTH write → DATA/COMMAND CCCD enable all happened before `t=0` and are not observable here (see HUMAN ACTION NEEDED, §8).
- **Reconnect:** after `0x0042` goes silent at `t≈155.9 s`, an **LE Enhanced Connection Complete (0x3e/0x0a, Status Success) on connection `0x0042` occurs at frame 1057 (`t=194.02 s`)** — the app reconnects. Immediately afterwards the app re-discovers services (Read By Type walk, frames 1085–1202), reads device-info handles, re-enables both CCCDs (frames 1258 `0x0029`, 1262 `0x0026`), and writes ACTIVATE `0x02` then `0x03` to `0x0025` (frames 1265–1274). **AUTH_KEY is never re-written after the reconnect** (see H11).
- **MTU:** Exchange MTU Request (client Rx MTU 247) at frame 1068 (`t=194.042 s`), Exchange MTU Response (server Rx MTU 517) at frame 1077 (`t=194.058 s`) → effective MTU **247** on `0x0042`. No MTU exchange is observed on `0x0040` in the capture.
## 2. Ordered command sequence — connect → first live notification

**Limitation:** the capture begins mid-session, so the connect/auth/subscribe prefix is not recorded. The first observable ATT traffic on `0x0042`:

| Frame | Time (s) | Conn | Direction | ATT PDU | Handle | Value |
|-------|----------|------|-----------|---------|--------|-------|
| 1 | 0.000 | 0x0042 | phone←device | Handle Value Confirmation (0x1e) | `0x0025` | — |
| 2 | 0.005 | 0x0042 | phone→device | Write Request (0x12) | `0x0025` | `01 05 00` |
| 4 | 0.043 | 0x0042 | phone←device | Write Response (0x13) | `0x0025` | — |
| 9 | 0.137 | 0x0042 | phone←device | **Notification (0x1b)** | **`0x0028`** | **`02 06 00`** ← first live notification in capture |
| 12 | 0.179 | 0x0042 | phone←device | Indication (0x1d) | `0x0025` | `01 06 00` |
| 13 | 0.181 | 0x0042 | phone→device | Confirmation (0x1e) | `0x0025` | — |
| 14 | 0.196 | 0x0042 | phone→device | Write Request (0x12) | `0x0025` | `02` (ACTIVATE) |

So the first live notification (frame 9) is **preceded by no ACTIVATE `0x02`** — it follows a `01 05 00` write (frame 2), but the capture is already mid-stream so this is steady-state, not stream start. The two stream (re)starts that *are* captured both begin with an **unsolicited device indication `05 XX 00` on COMMAND (`0x0025`)**, before any app write:

- Frame 399 (`t=34.067`, 0x0042): indication `05 25 00` → frame 401 write `01 05 00` → frame 404 (`t=34.426`) live notification `01 2b 9e` on DATA `0x0028`.
- Frame 1399 (`t=215.34`, 0x0042): indication `05 c0 00` → frame 1401 write `01 05 00` → frame 1410 (`t=216.05`) live notification `02 6d 9d` on DATA `0x0028`.

**Steady-state live cycle (connection `0x0042`, ~1–6 s cadence, app-driven), e.g. frames 399–418 (`t=34.07–40.24`):**

1. Device indication `05 XX 00` on COMMAND `0x0025` (+ confirmation 0x1e) — e.g. `05 25 00` (frame 399).
2. Phone write `01 05 00` to COMMAND `0x0025` (write response follows) — e.g. frame 401.
3. ~300 ms later, device **live notification on DATA `0x0028`** — e.g. `01 2b 9e` (frame 404).
4. Phone write `06 YY ZZ` to COMMAND `0x0025` — e.g. `06 46 cf` (frame 405).
5. Device indication `01 06 00` on `0x0025` (+ confirmation) — command ACK echoing the `06` command.
6. Phone write ACTIVATE `02` to `0x0025` — e.g. frame 410.
7. Device indication `01 02 00` (+ confirmation).
8. Device indication `05 XX 00` on `0x0025` (+ confirmation) — back to step 1.

Observed COMMAND ACK indications on `0x0025`: `01 06 00` (frame 12), `01 02 00` (frame 17), `01 03 00` (frame 1273), `05 2b 02` (frame 20), `05 0d 00` (frame 433), `05 c0 00` (frame 1399).  
A command `0x03` is written post-reconnect (frame 1270) and ACKed `01 03 00` (frame 1273).

## 3. Live vs history: same handle? How distinguished?

**No — they are on different connections and different handles in this capture:**

| Stream | Connection | Characteristic handle | ATT PDU | Direction | Sample hex |
|--------|------------|-----------------------|---------|-----------|------------|
| Live | `0x0042` | `0x0028` (DATA) | Notification (0x1b) | device → phone | `02 06 00` (frame 9), `01 2b 9e` (frame 404), `02 6d 9d` (frame 1410) |
| History bulk | `0x0040` | `0x001d` | Notification (0x1b) | device → phone | `da 98 00` (frame 742, first bulk record), `d3 33 00` … `db 54 00` (frames 921–1009) |
| History pacing | `0x0040` | `0x0020` | Write Command (0x52) | phone → device | `d6 29 00` (frame 740, first bulk write) |

**How they are distinguished:**
- By **connection handle** (`0x0042` vs `0x0040`) and **characteristic handle** (`0x0028` vs `0x001d`) — not merely by length.
- Live packets carry a **type byte at offset 0**: `0x01` (e.g. `01 2b 9e`, frame 404) or `0x02` (e.g. `02 06 00`, frame 9; `02 6d 9d`, frame 1410); length 3 bytes.
- History bulk records are also 3 bytes (`NN NN 00`, little-endian counter increasing across the burst) on handle `0x001d`, so **offset-0 type alone does not separate live from history** — the connection+handle does. (Whether byte 0 of `NN NN 00` is a type byte or part of a counter is unresolved; see §9.)
- COMMAND-channel indications (`0x0025`, e.g. `01 XX 00` ACKs, `05 XX 00` stream-start signals) are a third channel on `0x0042`.

Sample history bulk (connection `0x0040`), from fastest section (`t=192.21–192.24 s`, frames 1000–1006 — seven Write Commands in ~30 ms):

```
frame 1000  0x52 h=0x0020 d7 6f 41
frame 1001  0x52 h=0x0020 d7 70 4e
frame 1002  0x52 h=0x0020 d7 71 2f
frame 1003  0x52 h=0x0020 d7 72 02
frame 1004  0x52 h=0x0020 d7 73 20
frame 1005  0x52 h=0x0020 d7 74 78
frame 1006  0x52 h=0x0020 d7 75 39
```

## 4. How the sync starts: count / timestamp / range write? Total-size announcement?

**None observed.** The history bulk transfer on `0x0040` begins with a **phone write**, not a device announcement:

- Last `0x0042` traffic before bulk: frame 705 (`t=103.73`, write `01 05 00`). Then `0x0042` is silent until `t=155.93` (frame 764).
- First history bulk event: frame 740 (`t=141.896`, 0x0040): Write Command `d6 29 00` to handle `0x0020`.
- First history bulk notification: frame 742 (`t=142.236`, 0x0040): notification `da 98 00` on handle `0x001d`.

No phone write carries a count, timestamp, or record-ID range immediately before the bulk; no early notification announces a total size (there is no progress-bar total derivable from the capture). During re-discovery (`t=195.5–196.5 s`, 0x0042) the app reads handles `0x003b` → `02`, `0x0040` → `00`, `0x0043` → `00 00 00 00`, `0x0046` → `00`, `0x0049` → `00 00 00 00` — all zeros, **no total size decoded**.

The command `01 05 00` (constants.py `CMD_FETCH_HISTORY`) is written **identically every cycle** on `0x0042` throughout the capture (frames 2, 22, 42, 62, …, 1401, 1457) — it is an invariant periodic poll, not a range-encoded request (see H9 verdict). It is never sent on `0x0040`, and no `01 05 00` precedes the first bulk write on `0x0040` (the previous one on `0x0042` was 38 s earlier).

## 5. Chunking, end marker, CRC, phone ACKs

| Question | Finding | Evidence |
|----------|---------|----------|
| Payload size per notification | All notifications in the capture are **2–3 bytes**; no multi-byte chunking is needed | Frames 9, 29, 404 (live, 3 B); frames 742, 921–1009 (bulk records, 3 B); frames 1129+ (bulk, 3 B) |
| MTU constraint | **MTU = 247** negotiated (frames 1068/1077), far above the observed ≤3-byte payloads | Frames 1068 (`Client Rx MTU: 247`), 1077 (`Server Rx MTU: 517`) |
| Reassembly / out-of-order | Not required by this capture; every notification is a complete PDU | — |
| End marker | **None observed** — capture ends mid-transfer at frame 1747 (`t=255.94 s`), last event a bulk Write Command `d5 6d 00` on `0x0020` | Frame 1747 |
| CRC | None visible (2–3 byte PDUs have no trailer field) | — |
| Phone ACKs between bursts | Phone paces the download with fire-and-forget **Write Commands (0x52) on `0x0020`**; no write-with-response ACKs are interleaved with bulk notifications | Frames 740, 743, 745, 748, …, 1747 |
| Burst structure | Early bulk (~t=142–154 s): ~1 notification per 0.5 s. Late bulk (~t=192–256 s): notifications ~every 0.5 s, with phone Write Commands ~15–30 ms after each; one burst of 7 writes in ~30 ms at `t=192.21–192.24` | Frames 740–751; 1000–1006; 921–1009 |

**Notification cadence:** live ~every 450 ms in phase A (`t=0.14–4.45 s`, frames 9–325), then irregular ~1–6 s in phase C (`t=34–105 s`); history records ~every 0.5 s during bulk.

## 6. Hypothesis verdicts (H1–H6)

Each verdict traces to specific frame numbers in `plume_app_sync_20261105.pcapng`.

| # | Hypothesis | Verdict | Evidence (frame numbers) |
|---|------------|---------|--------------------------|
| **H1** | App starts the live stream with a write other than ACTIVATE `0x02` on COMMAND. | **Killed** | Both captured stream (re)starts begin with an **unsolicited device indication `05 XX 00` on COMMAND `0x0025`**, before any app write: frame 399 (`05 25 00`, `t=34.067`) → frame 404 first live notification; frame 1399 (`05 c0 00`, `t=215.34`) → frame 1410 live notification. No app write other than `02`/`03`/`01 05 00`/`06 YY ZZ` ever appears on COMMAND. |
| **H2** | ACTIVATE `0x02` is overloaded: first write arms sensing, later writes are keep-alives. | **Killed** | Streaming is already active at capture start: first notification frame 9 (`t=0.137`) precedes the first ACTIVATE write frame 14 (`t=0.196`). ACTIVATE `02` is written once per cycle *after* notifications (e.g. frames 9→14, 404→410), i.e. keep-alive only; nothing shows a first-write arming effect. |
| **H3** | Live 'NOW' values are polled via GATT reads, not DATA notifications. | **Killed** | Live values arrive exclusively as DATA notifications on `0x0028` (frames 9, 29, 404, 421, 1410). Zero Read Request/Response pairs on DATA during live phases. Reads (frames 1207–1243, `t=195.5–196.5`) touch device-info handles (`0x0012` "Flow", `0x0014` "02:00", `0x001a` "38.10", …) only. |
| **H4** | Device emits DATA only while measuring (motion/airflow/threshold); unattended captures were idle. | **Undecided** | Capture contains silence periods on `0x0042` (`t≈4.45–34 s`, `t≈105–156 s`, `t≈156–194 s`) but no motion/airflow/sensor-state information is present in an HCI capture, so the gate cannot be confirmed or killed. |
| **H5** | `FETCH_HISTORY 01 05 00` requires a preceding arming/wake/measure sequence. | **Killed** | `01 05 00` is written constantly on `0x0042` with no special preceding sequence, and history notifications arrive on a *different* connection (`0x0040`) where `01 05 00` is never sent. First bulk event is phone Write Command `d6 29 00` (frame 740) with no preceding arming write on either connection; last `01 05 00` before bulk was frame 705 (`t=103.73`, 38 s earlier). |
| **H6** | Download begins with a size/count-announcement notification, then chunked bulk, then an end marker. | **Killed (announcement) / Undecided (end marker)** | Bulk starts with a **phone Write Command** `d6 29 00` (frame 740), then device notification `da 98 00` (frame 742) — no size/count announcement notification from the device ever appears. Bulk records are 2–3 bytes; MTU 247 means no chunking is required (frames 1068/1077). Capture ends mid-transfer (frame 1747, `t=255.94 s`) so no end marker / final packet is observable. |

**Adjacent hypotheses (board H7/H8/H10/H11), directly observable here:**

- **H7** (MTU ~23 → ≤20-byte payloads): **Killed** — MTU 247 negotiated (frames 1068/1077); all payloads ≤3 bytes.
- **H8** (distinct end marker): **Undecided** — capture ends mid-bulk; no termination observable.
- **H10** (static factory AUTH_KEY): **Undecided** — no AUTH write appears anywhere in the capture (searched for `a5 97 14 69 30 b0 13 03`: absent); the session is already authenticated at `t=0` (frame 1 is a confirmation of a pre-capture indication).
- **H11** (AUTH re-written on every reconnect): **Killed** — after the `0x0042` reconnect (LE Enhanced Connection Complete, frame 1057, `t=194.02`) the app re-discovers services, re-enables CCCDs (frames 1258 `0x0029`, 1262 `0x0026`), writes ACTIVATE `0x02` then `0x03` (frames 1265–1274), but never re-writes AUTH_KEY.

## 7. Protocol summary for the coder

Established from this capture:

1. Connect to `<device_address>`, write AUTH_KEY (`a5 97 14 69 30 b0 13 03`, from `src/flow_bt/constants.py`) to the AUTH characteristic (`…0201`) with write-with-response — **verified working on real hardware by R1/R2/R3; not present in this capture because the session was already authenticated.**
2. Enable DATA notifications (CCCD `01 00`) and COMMAND indications (CCCD `02 00`) — the app re-enables both CCCDs after reconnect (frames 1258, 1262).
3. Live stream: device sends 3-byte notifications on DATA with type byte `0x01`/`0x02` at offset 0; the app polls with `01 05 00` on COMMAND every cycle and a sample arrives ~300 ms later; device ACKs commands via indications on COMMAND (`01 XX 00`); ACTIVATE `0x02` is written periodically (~5–6 s in phase C, ~450 ms in phase A) as keep-alive.
4. Command `0x03` is accepted and ACKed (`01 03 00`, frame 1273) post-reconnect — semantics unknown.
5. History bulk in this capture runs on a second concurrent connection (`0x0040`): phone paces with Write Commands on `0x0020` (`d6 29 00` first, frame 740), device streams 3-byte records on `0x001d` (`da 98 00` first, frame 742). No size announcement, no end marker, no CRC — capture ends mid-transfer.
6. Record/live payload layout (field offsets, units, timestamps, checksum) is **not resolved** by this analysis — left to R4/C3. A LE uint16 /1000 reading of some 3-byte packets yields plausible PM2.5 magnitudes (e.g. `01 2b 9e` → `0x2b9e`/1000 ≈ 11.2 µg/m³), but this is **unverified speculation**; do not implement parsers from it.

### Proposed known-good command sequence (spec for research/live_stream.py and research/history_download.py)

Handles MUST be discovered by UUID at runtime (`…0201` AUTH, `…0101` COMMAND, `…0102` DATA); the handle numbers below (`0x0025`/`0x0026`/`0x0028`/`0x0029`) are this capture's values only.

**live_stream.py:**
1. `connect()`; write AUTH_KEY to AUTH (`response=True`).
2. `start_notify(DATA)` → write `01 00` to DATA CCCD; (optionally) write `02 00` to COMMAND CCCD to receive command ACKs/indications.
3. Write ACTIVATE `02` to COMMAND (`response=True`) — accepted, kept ~every 5 s as keep-alive (do **not** treat it as the stream trigger: notifications precede the first `02` in this capture).
4. Poll loop: write `01 05 00` to COMMAND (`response=True`); expect a DATA notification `01 XX YY` / `02 XX YY` ~300 ms later; decode per R4/C3 parser.
5. Handle COMMAND indications (`01 XX 00` ACKs, `05 XX 00` stream-start signals); send confirmation after each indication.
6. Re-subscribe CCCDs after any reconnect (app re-enables both CCCDs post-reconnect, frames 1258/1262); do **not** re-write AUTH_KEY (H11 killed — auth persists across reconnect on bonded link).

**history_download.py:**
1. Same connect/auth/subscribe prefix.
2. History bulk in this capture used a **second concurrent connection**; a single-connection implementation should first be tried: write `01 05 00` to COMMAND repeatedly (as the app does, every cycle) and collect DATA notifications. **Unverified** — the capture does not show what triggers bulk start on a single connection (H5 killed, trigger undecided).
3. Expect chunked 2–3 byte records; no end marker → use timeout-based termination (H8 undecided); MTU 247 → no MTU-bound reassembly, but implement generic reassembly for safety.
4. Do not write any command that could delete or ack history (FORBIDDEN per protocol-hypotheses.md §5) until deletion semantics are proven by capture.

## 8. HUMAN ACTION NEEDED — exact hex writes for James to run

No live hardware interaction was performed in this task. James should run the research scripts against real hardware (address passed via CLI, never hardcoded, never committed):

**`research/live_stream.py <device_address> [seconds]`** — verify the live cycle:
1. Connect → write AUTH_KEY `a5 97 14 69 30 b0 13 03` to AUTH `…0201` (`response=True`).
2. Write `01 00` to DATA CCCD (enable notifications).
3. Write `01 05 00` to COMMAND `…0101` (`response=True`); expect a DATA notification on `…0102` within ~1 s.
4. Write ACTIVATE `02` to COMMAND every ~5 s (`response=False` keep-alive).
5. Record every notification (timestamp, size, hex) to a fixture; confirm type byte `0x01`/`0x02` at offset 0 and 3-byte length.

**`research/history_download.py <device_address> [seconds]`** — verify history download:
1. Same connect/auth/subscribe prefix.
2. Write `01 05 00` to COMMAND repeatedly (every ~5 s) as the app does.
3. Collect notifications; record sizes, cadence, and any final/end-marker packet; capture until the transfer ends or times out.
4. **FORBIDDEN:** do not send any history-delete or history-ack command until the capture proves deletion semantics.

## 9. Limitations and open questions (do not guess)

- Capture starts mid-session: connect/auth/initial-subscribe not observable; first live notification observed is frame 9, not stream start.
- Record/live payload layout unresolved → R4/C3. The `NN NN 00` bulk records and `XX YY` live bytes are not decoded here.
- History download transfer completion/end marker not observable — capture ends mid-transfer (frame 1747).
- Two concurrent connections (`0x0042` control, `0x0040` bulk) observed; interpreting `0x0040` as the app's history-bulk connection to the same sensor is consistent with the traffic but not provable from an HCI capture without BD_ADDR correlation ([SPECULATION]; alternative: a second device in range).
- AUTH_KEY write and pairing/encryption events not in capture; AUTH persistence across reconnect supported by observation (no re-auth after reconnect, H11 killed) but not proven for a fresh unbonded pairing.

## Files

- `docs/research/capture-analysis.md` — this document.
- `docs/handoffs/capture-analysis.md` — handoff for Reviewer/PM.
- Capture (gitignored, not committed, not quoted here): `research/captures/plume_app_sync_20261105.pcapng`.

