# R14 TASK: map history record types to air-quality channels and validate units

Read `docs/TASKS.md` and `docs/research/history-record-layout.md` first. The Flow 2 measures PM1, PM2.5, PM10, VOC, and NO2 (per the manufacturer's manual), and history records have the layout `[type:1][timestamp:4 LE][value:4 LE float32][extra:4]` with observed type codes `{0x00, 0x01, 0x02, 0x03, 0x04, 0x06, 0x07, 0x08, 0x0d}`. Which type is which pollutant, and in what unit, is UNMAPPED. The live stream is our one known anchor: the 7-byte live packet decodes as PM2.5 = uint16 LE at offset 3, divided by 1000, in µg/m³.

Mapping rule: a channel assignment is only accepted when it is supported by at least two independent anchors (below). Record confidence per assignment.

## STAGE 1 — offline value analysis (no hardware)

1. Write `research/r14_channel_analysis.py`: for each of the 178-record R4 fixture and the 28-record R13 fixture, group records by `record_type` and report: count, value (float32) min/median/max, and the `extra` 4 bytes decoded three ways (LE float32, LE uint32, two LE uint16s) with their distributions.
2. From the distributions, write a candidate table: e.g. a type whose values sit in 15-25 could be temperature (°C); 30-70 humidity (%); single-digit-to-tens PM (µg/m³); anything index-like (1-100 or 0-500) VOC/NO2. Note: values alone are weak evidence — label every candidate WEAK until confirmed by STAGE 2/3.
3. Also check cadence: are record timestamps spaced ~60 s per type (the Flow 2's stated measurement interval)? Report per-type timestamp spacing.
4. Deliverable: `docs/research/record-channel-analysis.md` with the distributions table and WEAK candidates. Commit.

## STAGE 2 — live-anchor hardware probe (James present: phone Bluetooth OFF, sensor awake next to dongle)

1. Write `research/r14_live_anchor_probe.py`: connect, subscribe, start the live stream (known PM2.5 decode), AND trigger a history fetch; capture 3-5 minutes. The goal: history records whose timestamps fall inside the live-stream window.
2. Compare: for each history record type with timestamps inside the live window, correlate its values against the live PM2.5 readings at the same seconds. The type that tracks live PM2.5 (within sensor noise) is the PM2.5 history channel — this also confirms the unit is µg/m³, not an index.
3. Log everything to `research/captures/` (gitignored). Deliverable: update `docs/research/record-channel-analysis.md` with the PM2.5 anchor result. Commit.

## STAGE 3 — app Rosetta-stone cross-reference (James + phone)

James opens the official Flow app, waits for it to sync, and notes the displayed values (PM2.5, PM10, VOC, NO2, and any temperature/humidity the app shows) plus the wall-clock time. The PC then immediately downloads history. Match records by timestamp to the app's displayed values.

1. Write `research/r14_app_crossref.py` (or extend the STAGE 2 script): download history, print all records from the last hour in a table (time, type, value) so James can eyeball-match against the app.
2. Repeat at 2-3 different times / air conditions if the first pass is ambiguous (e.g. once indoors, once near a window or kitchen).
3. Update `docs/research/record-channel-analysis.md`: final type→channel→unit table, each row labelled with which anchors support it (live-anchor, app-crossref, range-plausibility). Anything still ambiguous stays UNMAPPED with a note on what would resolve it.
4. Commit. Update `docs/TASKS.md`: R14 done. Handoff: `docs/handoffs/R14.md`.

## STAGE 4 — (optional, only if channels remain ambiguous) event probe

Controlled perturbations, one at a time, with a history download after each: breathe on the sensor (humidity/temperature spike), hold an alcohol wipe or hand sanitiser near it (VOC spike), peel an orange next to it (VOC spike). The channel that spikes is identified by the event time. Record results in the same analysis doc.

## Constraints (unchanged)

- Windows 11 PowerShell only; no `&&`; long runs via `Start-Process` + poll.
- Never commit MACs, secrets, or anything under `research/captures/`. Sensor MAC via CLI argument only.
- One BLE connection at a time; phone Bluetooth OFF during PC probes.
- Every claim in the analysis doc ties to a fixture, log, or app observation.
