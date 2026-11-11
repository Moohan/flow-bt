# Research — COMMAND handle write inventory (Task 2)

**Role:** Researcher (capture re-analysis only; no hardware interaction for this part).
**Status:** complete.
**Source:**
- `research/captures/plume_app_full_20261109.btsnoop` (Nov 9 app session; 3231 btsnoop records; gitignored; parsed with `research/btsnoop_writes.py` / `research/btsnoop_condensed.py`).
- `research/captures/plume_app_sync_20261105.pcapng` (Nov 5 app sync; 1747 Enhanced Packet Blocks; parsed with `research/pcapng_inventory.py` / `research/pcapng_command_inventory.py`).
- Context: `docs/research/app-session-sequence.md` (Nov 9 btsnoop session reconstruction).

**Rule:** Report byte-level observations only; no speculation beyond the bytes. No MAC addresses or secret values in committed files. Handle numbers are capture-local.

## 1. Question

Enumerate EVERY ATT write to the COMMAND characteristic handle in both captures (complete and truncated), with visible bytes, timestamp, and what device->phone traffic followed within 2 seconds (DATA notification, indication, or nothing). Key questions:
- Are DATA chunks preceded by truncated multi-byte writes (parameterised commands we cannot yet read)?
- Is the bare `0x06` possibly an acknowledgement rather than the fetch command?
- Does the Nov 5 pcapng contain COMPLETE write records without truncation, and if so what are the full command values?

## 2. Handle mapping (capture-local)

| capture | COMMAND handle | DATA handle | AUTH handle | notes |
|---|---|---|---|---|
| Nov 9 btsnoop | 0x0025 | 0x0028 | 0x002c | per `docs/research/app-session-sequence.md` |
| Nov 5 pcapng | 0x0025 | 0x0028 | — | same values in this capture |

COMMAND = 0x0025 in both captures. DATA notifications flow on handle 0x0028. Production code must discover characteristics by UUID, never hardcode handles.

## 3. Nov 5 pcapng — complete command inventory

`plume_app_sync_20261105.pcapng`: 1747 packets, connection 0x0042. Every phone->device write to COMMAND 0x0025 is an ATT WRITE_REQ. 95 writes total:

| value | count | truncated? | what follows within 2 s |
|---|---:|---|---|
| `02` (ACTIVATE keep-alive) | 32 | No (complete) | WRITE_RSP, then COMMAND indication `01 02 00` (live reading) |
| `01 05 00` (FETCH_HISTORY, old form) | 31 | No (complete) | WRITE_RSP, then DATA notifications on 0x0028 |
| `06 <params>` | 31 | **Yes (all truncated)** | WRITE_RSP, then COMMAND indication `01 06 00` (ack); **no DATA** |
| `03` | 1 | No | (not followed by DATA within 2 s) |

### F1 — Nov 5 contains COMPLETE write records (full values extractable)

The `02` and `01 05 00` writes are NOT truncated. Full values:
- ACTIVATE = `02` (1 byte)
- `01 05 00` = 3 bytes

Every `01 05 00` write is followed within ~40 ms by a WRITE_RSP and then DATA notifications on handle 0x0028 (e.g. `02 65 8b`, `3e 00 80`, `02 06 00`, …). So in this capture, `01 05 00` is the command that precedes history DATA chunks.

### F2 — The `06` write is NEVER bare; it is always a TRUNCATED multi-byte parameterised command

All 31 `06` writes are truncated (L2CAP datalen 12, only the leading `06` plus 1–2 parameter bytes visible before recorder cut-off), e.g. visible prefixes:
`06 e0 90`, `06 2f 9b`, `06 ef fb`, `06 44 b9`, `06 e2 75`, `06 a9 ee`, `06 9b 5a`.

The full `06` value is NOT recoverable from the capture (trailing bytes dropped by the recorder). Each `06` write is followed within ~30 ms by a WRITE_RSP (write accepted) and then a COMMAND indication `01 06 00` on handle 0x0025. **No DATA notification follows a `06` write within 2 s.**

### F3 — DATA chunks are preceded by complete `01 05 00`, NOT by truncated `06` writes

Every DATA notification burst on handle 0x0028 is preceded (tens of ms earlier) by a complete `01 05 00` WRITE_REQ to COMMAND 0x0025, not by a `06` write. The `06` command is followed only by an ack (`01 06 00`).

### F4 — Is bare `0x06` an acknowledgement rather than the fetch command?

A clean bare `0x06` is never observed on the wire in either capture — every `06` is a truncated multi-byte command (`06` + parameters). In the Nov 5 pcapng, `06` is followed by an ack (`01 06 00`) and no DATA, while `01 05 00` is followed by DATA. This supports the hypothesis that `0x06` behaves more like an acknowledgement/completion command than the history fetch trigger — but because the `06` command's parameter bytes are unrecoverable (truncated), this cannot be confirmed or ruled out. UNKNOWN.

## 4. Nov 9 btsnoop — COMMAND write inventory

`plume_app_full_20261109.btsnoop`: 3231 records, two app sessions on ACL 0x0042. Writes to COMMAND 0x0025:

| count | value | truncated? | visible bytes |
|---:|---|---|---|
| 16 | `06` | **Yes (all)** | only `06` seen (L2CAP plen 12, captured 8 → full value 5 bytes, 4 missing) |

Every `06` write is an ATT WRITE_REQ (response=True); no WRITE_CMD. All are truncated: the recorder dropped the trailing 4 value bytes, so the full `06` command is unrecoverable (same truncation class as the AUTH writes to 0x002c, which lost 4 of 8 bytes each).

### F5 — In Nov 9, `06` IS followed by DATA (history flows)

For each `06` write to COMMAND 0x0025, within ~0.2–1.1 s the device sends a COMMAND indication on 0x0025 (`01 02 00` or `05`), and for 7 of the 16 writes DATA notifications on handle 0x0028 also follow within 2 s (e.g. after write #01969 at t+1635.706 s: DATA chunk at t+0.353 s, then a sustained stream of DATA notifications).

So in the Nov 9 capture, the `06` write to COMMAND IS associated with history DATA flowing — consistent with `docs/research/app-session-sequence.md`: per-session AUTH write → `0x06` FETCH_HISTORY → collect DATA → paginate with repeated `0x06`.

## 5. Cross-capture comparison (key contradiction)

| aspect | Nov 5 pcapng | Nov 9 btsnoop |
|---|---|---|
| `06` on wire | truncated multi-byte (`06 XX YY …`) | truncated multi-byte (`06` + 4 missing) |
| `06` followed by DATA within 2 s? | **No** — followed by ack `01 06 00` only | **Yes** (7/16 writes) — DATA follows |
| What precedes DATA? | complete `01 05 00` | `06` (after per-session AUTH write) |
| Complete (non-truncated) writes? | Yes: `01 05 00`, `02` | No — all writes truncated by recorder |

The two captures disagree on whether `06` triggers DATA. Since the `06` command's parameter bytes are unrecoverable in both captures, the two `06` commands may be DIFFERENT commands (different hidden parameters). `0x06` alone is not a well-defined command on the wire — it is always parameterised and truncated.

## 6. Summary of what is measured vs unknown

**Measured:**
- COMMAND handle = 0x0025 in both captures; DATA = 0x0028.
- All phone->device COMMAND writes are ATT WRITE_REQ (response=True); no WRITE_CMD for AUTH/FETCH_HISTORY.
- Nov 5: complete extractable commands `01 05 00` (→ DATA) and `02` (ACTIVATE, → live).
- `06` is never bare: always a truncated multi-byte parameterised command in both captures.
- Nov 5: `06` → ack `01 06 00`, no DATA. Nov 9: `06` → DATA flows (after AUTH write).
- Recorder truncation hides the trailing bytes of every multi-byte command (Nov 5 `06`: 1–3 bytes visible of a 12-byte L2CAP payload; Nov 9 `06`: 1 byte visible of 5; AUTH writes: 4 of 8 bytes).

**Unknown:**
- The full `06` command value (parameters) in both captures — unrecoverable due to recorder truncation.
- Whether Nov 5 `06` and Nov 9 `06` are the same or different commands.
- Whether `0x06` is an acknowledgement, a fetch command with parameters, or both depending on parameters.
- Why `01 05 00` triggers DATA in Nov 5 but capture-analysis-2 (Nov 9 / PC experiments) associated history with `06`.

## 7. Files
- `research/pcapng_inventory.py`, `research/pcapng_command_inventory.py` — Nov 5 pcapng parsers
- `research/btsnoop_writes.py`, `research/btsnoop_condensed.py` — Nov 9 btsnoop parsers
- `research/captures/pcapng_inventory.txt`, `research/captures/pcapng_command_summary.txt` — Nov 5 dumps
- `research/captures/btsnoop_out2.txt`, `research/captures/btsnoop_condensed.txt` — Nov 9 dumps
- Captures (gitignored, never committed): `plume_app_sync_20261105.pcapng`, `plume_app_full_20261109.btsnoop`

## 8. Task 3 — hardware cross-check: reordered connect cycle

Ran `research/auth_replay_reordered.py` against real hardware (no phone sync; the sensor was connectable). Sequence: connect → subscribe DATA notify (handle 39) + COMMAND indicate (handle 36) CCCDs FIRST → read AUTH mailbox → write that exact value back to AUTH → write bare `0x06` to COMMAND → capture 60 s, logging every notification.

- AUTH mailbox read: `ba 26 f3 6a 3e 26 0e 03` (len 8) — matches cycle 24's value; the mailbox persists the last app-written value.
- AUTH write accepted; COMMAND write `06` accepted.
- 60 s capture: **Notifications=1, DATA=0, COMMAND_indications=0**. The single event was `01 06 02` (the FETCH_HISTORY ack).
- **History did NOT flow.** Run log: `research/captures/auth_replay_reordered_20261110_145205Z.log` (gitignored).

This matches the capture finding that `06` alone yields only an ack (`01 06 00` in Nov 5 / `01 06 02` here), and confirms that reordering the subscription before the auth write does not enable history download. The per-session AUTH derivation remains the missing piece.


## 9. Nov 10 bugreport btsnoop — R10 truncation check and write inventory

**Source:** `research/captures/r10_btsnoop_hci_last_20261110_2044Z.log` and
`..._hci_20261110_2044Z.log`, extracted from the bugreport zip
`r10_bugreport_20261110_2044Z.zip` (taken ~2026-11-10 20:44 UTC while the Plume
app was open; phone USB-connected). Parsed with `research/btsnoop_r10_analysis.py`
(standard btsnoop: 20-byte file header, 24-byte BE record headers, HCI data
starts directly with the type byte). Both files parse cleanly to EOF
(6130 records / 308059 bytes and 905 records / 37950 bytes; data from record
offset 44). Record-offset-44 parsing skips one torn leading record in each
file. No MAC addresses are quoted here (placeholder `<addr>`); handle numbers
are capture-local.

### F1 — The window contains a real GATT connection + history download, not just scanning

One established connection (handle 65; connection predates the capture window,
so no LE Connection Complete event is captured) with MTU negotiated to 247
(client) / 517 (server), twice (t≈+23191 s and t≈+23286 s relative to the
first record). Two app sessions on that connection:

- **Session 1 (t≈+23194 s):** subscribe to CCCDs (0x0029, 0x0026), 8-byte AUTH
  write to 0x002C, ACTIVATE `02` — live stream only, **no history traffic**.
- **Session 2 (t≈+23289→+23362 s):** same preamble, then `01 05 00` at t≈+23290.474 s
  followed by the first DATA notification on 0x0028 at t≈+23290.562 s — **a full
  history download: 265 DATA notifications / 43,912 bytes**, interleaved with
  ACTIVATE `02` keep-alives and `05 <LE-uint32>` COMMAND indications whose value
  counts down during the download (observed max 717, min 13; final `05 0f 00 00 00`
  at t≈+23358.339 s), a final 15-byte DATA NTF at t≈+23358.736 s, then silence.
  No disconnect captured in-window; interleaved `Disconnect Complete status=0x01`
  events are concurrent scan/failed-connection noise (app was scanning per logcat).

### F2 — Truncation check: NO truncated writes in this capture

- AUTH writes to 0x002C: 3 observed, **all exactly 8 bytes** (session values
  `[AUTH_RESP_S1]`, `[AUTH_RESP_S2]` from the `.last` file, plus a third 8-byte
  value in the small `.log`) — contrast the Nov 9 btsnoop where the recorder
  showed only 4 of 8 AUTH bytes.
- COMMAND writes to 0x0025: 275 writes = 93× `02` (1 B), 91× `01 05 00` (3 B),
  91× `06 XX XX XX XX` (5 B). **All complete; none truncated.** Every `06` has
  distinct 4 parameter bytes (91 distinct values) — pagination cursors, not a
  bare command.
- In the small `.log` file (second app session on handle 64): same pattern,
  AUTH 8 bytes, `06 d2 f4 2a 5f` complete.

### F3 — Which command precedes DATA notifications

`01 05 00` initiates history DATA (first NTF 0.09 s after the write). Thereafter
each complete 5-byte `06 XX XX XX XX` write is followed by IND `01 06 00` and
more DATA chunks — `06` paginates the download. Bare `0x06` is never observed;
every `06` carries 4 parameter bytes. `03` elicits a `05 <LE-uint32>` indication
(countdown/progress); `02` elicits the live-reading indication `01 02 00 ...`.

### F4 — Handle mapping (this capture, identical to Nov 9)

| characteristic | handle | notes |
|---|---|---|
| AUTH (`…0201`) | 0x002C | 8-byte per-session write |
| COMMAND (`…0101`) | 0x0025 | write+indicate |
| DATA (`…0102`) | 0x0028 | notify, 240-byte MTU-limited chunks |
| DATA CCCD | 0x0029 | subscribe `01 00` |
| COMMAND CCCD | 0x0026 | subscribe `02 00` |

Code must discover characteristics by UUID, never hardcode handles.

### F5 — Stage 2a: `06` pagination cursor parameter pattern (all 91 values)

Source: main capture session 2 download window (t=+23290→+23358 s), every
5-byte `06 XX XX XX XX` WRITE_REQ to COMMAND 0x0025, in capture order
(full list with timestamps: `research/captures/r10_stage2_dump.txt`).

- 91 writes; all 4-byte parameter values are **distinct** and **non-monotonic**
  (LE uint32; consecutive deltas range −3,400,608,226 to +3,549,615,789, no
  repeated delta; values span the full 32-bit range, e.g. #00 `06 03 c4 a2
  97`, #01 `06 9f 55 c5 46`, #02 `06 60 e7 ab c0`, …).
- Timing: one `06` per ~0.59 s cycle (first at t=+23290.813s, last at
  t=+23358.747s); each `06` is followed by a DATA burst within ~0.05–0.35 s.
- Correlation checks: the parameter shows no relationship to elapsed time,
  cumulative DATA byte offsets, cumulative notification count, or the `05`
  countdown value at the same instant — it is full-range random-looking.

**Conclusion:** the 4-byte parameter is an opaque device-side cursor/token.
It cannot be synthesized by the PC, so the PC **must reuse `01 05 00`** (which
the app re-sends every cycle) to keep the download going rather than
attempting to generate `06` cursors. This is the basis for the C6 client
behaviour: trigger with `01 05 00`, re-request on stall, end on silence.

### F6 — Stage 2b: `05 <LE-uint32>` indication vs bytes/records delivered

91 `05` COMMAND indications, approximately one per download cycle
(full table with delivery state: `research/captures/r10_stage2_dump.txt`).

- Values: min 13, max 717 — matches the R10 observation range. Final
  indication `05 0f 00 00 00` = 15 at t=+23358.339s, exactly when
  15 bytes / 1 notification remain; the final 15-byte DATA NTF follows at
  t=+23358.736s, then silence.
- Mid-download values bounce in a narrow band (514–717, e.g. 565, 514, 672,
  527, 680 …) and equal **neither** `bytes_remaining` nor `count_remaining`
  at the indication timestamp (exact matches: 1 of 91 against bytes
  remaining, 0 of 91 against notifications remaining). Not monotonic.
- The first `05` (t=+23290.463s, value 565) precedes any DATA delivery — it
  is the response to the `03` status write, not a progress sample.

**Conclusion:** the `05` indication is a device-side progress/status hint,
not a precise countdown of bytes or records remaining. The download's
end signal must remain a silence timeout after the final DATA chunk (existing
state-machine behaviour), with `05` indications logged as corroborating
evidence only. Nothing in `src/` implements `05` semantics as fact.

### Files
- `research/btsnoop_r10_analysis.py`, `research/r10_timeline.py` — parsers
- `research/captures/r10_btsnoop_hci_*_20261110_2044Z.log` — extracted btsnoop logs
  (gitignored, never committed)
- `research/captures/r10_btsnoop_analysis.txt`, `r10_event_timeline.txt` — full
  decode dumps (gitignored)


