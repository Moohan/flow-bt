# REVIEW TASK: reviewer pass on R13 and C7

You are the Reviewer (read-only: you never edit code; you write numbered findings into the handoffs under a `## Review` heading, then update `docs/TASKS.md` review notes).

Review these against evidence on disk:

1. `docs/handoffs/R13.md` — verify: the variant matrix matches the run logs under `research/captures/` (gitignored, readable locally); the V1 fixture (3 notifications, 244/244/52 bytes) exists and matches the history record layout; the claim that no GATT/ATT error codes occurred is supported by the logs.
2. `docs/research/auth-value-structure.md` — re-run `python research/auth_timestamp_rederivation.py` and confirm the 20/20 claim matches actual output; spot-check at least three samples by hand (decode both uint32 fields yourself).
3. `docs/research/r10_att_timeline.md` — run `python research/r10_att_decode.py` and confirm the negative observations (no CCCD writes, no MTU exchange, no `02`/`03`/`01 05 00` writes in the R10 capture) and the session timelines match the decoder output.
4. `docs/handoffs/C7.md` and the C7 code changes — confirm: `build_auth_payload` implementation matches the verified model; tests pass and lint is clean (run them); the fixture contains no MAC; the hardware confirmation outcome is honestly recorded.

Classify each finding Critical / Warning / Note. Critical findings must be fixed before the tasks stay done. Commit only your review edits (`Review: R13 and C7 reviewer pass`), never captures or MACs.