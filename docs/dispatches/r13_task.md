# R13 TASK: AUTH payload reinterpretation (time-sync model) and positive-control history fetch

You are continuing the flow-bt reverse-engineering project. Read `docs/TASKS.md` first for project state and conventions. Two independent frontier-model reviews of the project were received on 2026-11-12 and are being added in this task. Their combined effect is a major reinterpretation of the AUTH characteristic. Work stage by stage; commit after each stage.

## Background you must accept for this task

The reviews reinterpreted the 8-byte AUTH payload. The new model, verified arithmetically against every documented sample:

- Bytes 0-3: **Unix seconds, uint32 little-endian** (not a 16-bit counter plus a day constant).
- Bytes 4-7: **milliseconds since UTC midnight, uint32 little-endian** (not per-session random + slow counter).
- Invariant observed in 16 of 16 documented samples: `ms_today // 1000 == unix_seconds % 86400`, with the ms field carrying sub-second precision.
- The old "day constant" (bytes 2-3: `f1 6a`, `f3 6a`, `f4 6a`) is simply the high word of the Unix timestamp, which advances every 65,536 s (18 h 12 m 16 s), not per calendar day.
- The old T0 counter model (`(unix - 1794310242) mod 65536`) was a local fit that absorbed a \~98 s systematic lag between the embedded timestamp and the PC observation time. It is RETIRED.
- Known arithmetic error to correct: R7 bytes 6-7 `b5 02` decode to 693, not 757; the claim that bytes 6-7 "decrease across sessions" is void.
- Consequence: AUTH may be a time-setting/synchronisation characteristic, not an authentication token. The R11/R12 replay failures are no longer evidence of a secret; the probes also omitted the app's `02` -&gt; `03` preamble, and pending-history state was uncontrolled.

The one open question in the new model: whether the ms field is UTC-based or local-time-based (all captures are November, UK, where they coincide).

## STAGE 0 — Housekeeping and review intake

1. Run `git status`. Commit any pending R12 deliverables left by the interrupted session (`docs/handoffs/R12.md`, `docs/research/auth-value-structure.md`, `research/r12_fresh_sync_probe.py`) with message `R12: fresh-sync probe and Stage 3 analysis`.
2. James has placed `ChatGPT-review-12-Nov.md` and `Gemini-review-12-Nov.md` in the repo root. Move them to `docs/reviews/` and commit as `R13: intake frontier-model reviews`. Do not edit their content.
3. Update `docs/TASKS.md`: mark R12 complete; add R13 "AUTH time-sync reinterpretation and positive-control fetch" as in-progress; add a note that the previously drafted R12b experiment (forge bytes 0-1, replay rest) is SUPERSEDED and must not be run, because it would construct an internally inconsistent payload under the new model.

## STAGE 1 — Offline re-derivation from raw captures (no hardware)

1. Write `research/auth_timestamp_rederivation.py`:
  - Parse every complete 8-byte AUTH write available in the repo's capture parsers and every logged mailbox value under `research/captures/` (gitignored; read locally, never commit).
  - For each sample, decode `unix = u32 LE bytes 0-3`, `ms_today = u32 LE bytes 4-7`, and assert `ms_today // 1000 == unix % 86400`.
  - Report per-sample: decoded UTC time, time-of-day from ms field, relation pass/fail, and offset between embedded time and the capture's own timestamp where available.
  - Handle the possibility that some stored samples record bytes 4-7 in integer order rather than wire order; try both readings and report which fits.
2. Run it. Expected: all documented samples pass. Any failure is a finding — investigate before proceeding.
3. Rewrite `docs/research/auth-value-structure.md`:
  - New model as stated in Background, with the verification table.
  - Retire the T0 counter model, "day constant", "per-session random", and "slow counter" interpretations; document the \~98 s observation-lag finding and the R7 `b5 02` = 693 correction.
  - Record the UTC-vs-local open question and the midnight-boundary test that would resolve it.
4. Commit: `R13: AUTH payload re-derived as dual uint32 time fields`.

## STAGE 2 — Offline: exact R10 ATT-level timeline (no hardware)

1. From the R10 btsnoop capture, produce an ATT-level timeline from first visible CCCD write to first DATA notification: MTU exchange (values), CCCD writes (handle, value, order), AUTH write (opcode, handle, value, timestamp), `02` write, `03` write, the `05` indication and its ATT confirmation, then the first DATA notification and the first `06` pagination write.
2. Deliverable: `docs/research/r10_att_timeline.md`, ending with a one-block "reference sequence" that a PC client must reproduce, including write types (Write Request vs Command) and indication confirmations.
3. Commit: `R13: R10 ATT-level timeline and reference sequence`.

## STAGE 3 — Hardware positive control and ablations (James present)

Write `research/r13_positive_control.py`. Requirements:

- Connect (sensor MAC via CLI argument only; never log or commit it), discover services, subscribe to DATA notify and COMMAND indications, request MTU 247, and log the negotiated MTU.
- Generate the payload from a single clock sample: `unix_seconds = int(t); ms_today = int((t % 86400) * 1000)`; payload = `unix_seconds.to_bytes(4,'little') + ms_today.to_bytes(4,'little')`. Log both the UTC and local-time variants of the payload to the capture log.
- Write AUTH as a Write Request (response=True). Catch and log the exact GATT/ATT error code on every write; never swallow exceptions.
- Then send `02`, send `03`, wait for and confirm the `05` indication, then send `01 05 00`. Capture 60 s. Log DATA notification count and total bytes, and every COMMAND indication raw.

Run these variants, each on a fresh connection, in this order, logging everything:

- **V1 positive control:** full sequence above.
- **V2 no-AUTH:** identical but omit the AUTH write.
- **V3 no-preamble:** AUTH + `01 05 00` only (omits `02`/`03`).
- **V4 stale-consistent:** payload generated from a clock sample 300 s in the past, rest identical to V1.
- **V5 inconsistent-fields:** V1 payload with the ms field replaced by a value consistent with a different second.

Between variants, note that a successful download may consume pending history; do not assume identical state across variants. If V1 produces DATA, stop the ablations, save the fixture, and run the existing C6 hardware confirmation (fetch -&gt; parse -&gt; CSV) to demonstrate end-to-end function.

Deliverables: `docs/handoffs/R13.md` with the variant matrix, raw outcomes, and GATT error codes; run logs under `research/captures/` (gitignored). Commit: `R13: positive-control history fetch and ablation results`.

## Interpretation matrix (record in the handoff)

- V1 DATA, V3 silent: the `02`/`03` preamble was the blocker; auth-token theory dead.
- V1 DATA, V2 DATA: AUTH write is not required for history at all.
- V1 DATA, V4 silent: freshness/time-validation is real; binary-search the window later.
- V1 DATA, V5 silent: firmware checks internal consistency of the two time fields.
- All variants silent despite V1 matching the R10 reference sequence: pivot to transport diffing and then APK static analysis (jadx) as the main line.

## Constraints (unchanged)

- Windows 11 PowerShell only: no bash, no `&&`; shell tool 30 s timeout, so long scripts run via `Start-Process` plus polling.
- Never commit MACs, secrets, or anything under `research/captures/`. Sensor MAC via CLI argument only.
- One BLE connection at a time; advertising is intermittent, use 15-20 s scan windows.
- Every claim in handoffs must tie to a capture or log line, per project convention.
