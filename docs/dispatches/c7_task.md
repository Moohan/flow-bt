# C7 TASK: migrate client auth to the time-payload model; end-to-end history confirmation

Read `docs/TASKS.md` first for project state and conventions. R13 (docs/handoffs/R13.md) proved on real hardware that history flows when the client writes a fresh time-payload AUTH value. The existing client still writes the obsolete static `AUTH_KEY`, which is why the R13 C6 CLI confirmation returned "No history data received from device". This task migrates the client and re-runs the end-to-end confirmation.

## Background (verified in R13 — treat as established)

- AUTH payload = 8 bytes: `unix_seconds` (uint32 little-endian, bytes 0-3) + `ms_since_UTC_midnight` (uint32 little-endian, bytes 4-7), invariant `ms_today // 1000 == unix_seconds % 86400`. See docs/research/auth-value-structure.md.
- Proven working sequence (R13 V1, real device): connect → subscribe DATA notify + COMMAND indicate → WRITE_REQ AUTH (time payload, UTC clock) → WRITE_REQ `02` → WRITE_REQ `03` → WRITE_REQ `01 05 00` → DATA notifications (244-byte chunks).
- The `05` indication is NOT required: V1 received none and DATA still flowed. Log it if seen; never block on it.
- Bleak 3.0.2 on WinRT: pass `use_cached_services=False` to `BleakClient` (the OS cache returns a partial GATT table missing the `30390100` service on this machine). MTU negotiates to 247 automatically.
- Discover AUTH (`30390201…`), COMMAND (`30390101…`), DATA (`30390102…`) by characteristic UUID across all services; never hardcode handles.
- The static `AUTH_KEY` value is obsolete.

## STAGE 0 — Housekeeping

1. `git status`. Confirm the R13 commits are present (`0b0c40f`, `3d77da7`, `9d8afa8`). Report anything unexpected. Do not commit files you did not create (the `docs/handoffs/R11.md` modification and the `r*_task.md` prompt files predate this task).

## STAGE 1 — Code (no hardware)

1. Add `build_auth_payload(unix_seconds: int) -> bytes` (constants.py or a small new auth module): 8 bytes, both fields uint32 little-endian, ms field derived as `int((unix_seconds % 86400) * 1000)`. Mark `AUTH_KEY` deprecated with a comment pointing at docs/handoffs/R13.md.
2. `src/flow_bt/client.py`: in the connect/auth path, replace the static `AUTH_KEY` write with: sample `time.time()` once, write `build_auth_payload(...)` to AUTH as a Write Request (`response=True`), then write `02`, then write `03` to COMMAND. Keep the existing `01 05 00` fetch logic unchanged. Ensure nothing blocks waiting for the `05` indication.
3. Fixture: copy `research/captures/r13_V1_fixture_20261112_110337Z.hex` to `tests/fixtures/history_r13_20261112_1103Z.hex` (3 DATA notifications, 244/244/52 bytes; record bytes only, no MAC — verify before committing).
4. Tests:
   - `build_auth_payload`: returns 8 bytes; little-endian fields; invariant holds for several timestamps including one just after UTC midnight; one known-vector test.
   - Update client tests that asserted an `AUTH_KEY` write to assert the time-payload write instead.
   - Parser test against the new fixture: notifications reassemble and parse per docs/research/history-record-layout.md.
5. `ruff` + `mypy` clean; full suite passes. Commit: `C7: client auth migrated to time-payload model`.

## STAGE 2 — Hardware end-to-end confirmation (James present)

Prerequisites: phone Bluetooth OFF; sensor next to the dongle, button pressed to wake it; fresh sensor data recorded since the last official-app sync (do not open the app before the run).

1. Run `flow-bt history <addr> --out research/captures/c7_confirmation_<stamp>.csv` (MAC via CLI argument only, never logged or committed). Long-running: `Start-Process` + poll.
2. Expected: a CSV containing parsed history records. Record notification/byte counts and the parsed record count.
3. If silent: save the logs, record the outcome honestly in the handoff, and do not loop manual retries beyond the client's built-in retry behaviour.

## STAGE 3 — Handoff

1. Write `docs/handoffs/C7.md`: what changed, test counts, lint status, hardware outcome (record count or silence + evidence), open items.
2. Update `docs/TASKS.md`: C7 done (or blocked, with reason).
3. Commit: `C7: end-to-end history confirmation` (handoff + TASKS.md; never commit captures or MACs).

---

# Reviewer Pass Prompt (run after C7)

Save as `review_r13_c7_task.md` in the repo root and dispatch the same way.

---

# REVIEW TASK: reviewer pass on R13 and C7

You are the Reviewer (read-only: you never edit code; you write numbered findings into the handoffs under a `## Review` heading, then update `docs/TASKS.md` review notes).

Review these against evidence on disk:

1. `docs/handoffs/R13.md` — verify: the variant matrix matches the run logs under `research/captures/` (gitignored, readable locally); the V1 fixture (3 notifications, 244/244/52 bytes) exists and matches the history record layout; the claim that no GATT/ATT error codes occurred is supported by the logs.
2. `docs/research/auth-value-structure.md` — re-run `python research/auth_timestamp_rederivation.py` and confirm the 20/20 claim matches actual output; spot-check at least three samples by hand (decode both uint32 fields yourself).
3. `docs/research/r10_att_timeline.md` — run `python research/r10_att_decode.py` and confirm the negative observations (no CCCD writes, no MTU exchange, no `02`/`03`/`01 05 00` writes in the R10 capture) and the session timelines match the decoder output.
4. `docs/handoffs/C7.md` and the C7 code changes — confirm: `build_auth_payload` implementation matches the verified model; tests pass and lint is clean (run them); the fixture contains no MAC; the hardware confirmation outcome is honestly recorded.

Classify each finding Critical / Warning / Note. Critical findings must be fixed before the tasks stay done. Commit only your review edits (`Review: R13 and C7 reviewer pass`), never captures or MACs.
