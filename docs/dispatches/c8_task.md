# C8 TASK: replace the hardcoded history timestamp window with a dynamic one

Read `docs/TASKS.md` first. This is a small, urgent correctness fix in `src/flow_bt/protocol.py`. No hardware is needed.

## The defect

`parse_history_records()` filters candidate record starts by a hardcoded plausibility window:

```python
HISTORY_TS_LO: int = 0x6AF10000
HISTORY_TS_HI: int = 0x6AF60000
```

`HISTORY_TS_HI = 0x6AF60000` corresponds to **2026-11-12T18:05:52Z**. Any history record recorded after that instant carries a larger timestamp, fails the window, and is silently dropped — `parse_history_records()` returns 0 records. The tool worked today because the confirmation run (15:25Z) predated the boundary; **as of this evening every new download parses to zero records.** The window was widened once already (C7, from `0x6AF20000`) — widening it again each session is not a fix.

## Required change

Make the window relative to the current clock instead of hardcoded hex constants:

1. In `src/flow_bt/protocol.py`:
   - Change `parse_history_records(data: bytes, *, ts_lo: int | None = None, ts_hi: int | None = None)` to accept optional explicit bounds.
   - Defaults computed at call time: `ts_hi = int(time.time()) + 48 * 3600` (records may carry a small future skew) and `ts_lo` as a fixed sane floor (e.g. `1600000000`, September 2020 — well before any Flow 2 data). Remove the `HISTORY_TS_LO`/`HISTORY_TS_HI` module constants or keep them only as the default floor value, clearly documented.
   - Update the module docstring and the "Plausible Unix-epoch window" comment to explain WHY a dynamic window is required (hardcoded windows silently expire; see this task and docs/handoffs/C7.md).
2. Tests (`tests/test_protocol.py`):
   - Existing fixture tests (R4 Nov-9 capture: 178 records; R13 fixture: 28 records) must still pass unchanged.
   - New: a synthetic record with `timestamp = int(time.time())` parses; one with `timestamp = int(time.time()) + 30*24*3600` (30 days out) does not; one with `timestamp = 1500000000` (2017, below the floor) does not; explicit `ts_lo`/`ts_hi` arguments override the defaults.
3. `ruff` + `mypy` clean; full suite passes. Commit: `C8: dynamic history timestamp window (hardcoded window expired 2026-11-12T18:05Z)`.

## Out of scope

Any change to record framing, the AUTH payload, or the client. This task touches only the timestamp plausibility window and its tests.

## STAGE 2 — handoff

1. Write `docs/handoffs/C8.md`: the defect (with the boundary arithmetic), the fix, test counts.
2. Update `docs/TASKS.md`: C8 done.
3. Commit: `C8: handoff and board update`.

Note for James: after this task, run the reviewer pass (`review_r13_c7_task.md`, extended below to also cover C8).

---

# Reviewer prompt addendum

Before dispatching `review_r13_c7_task.md`, append this item to its numbered list:

```
5. `docs/handoffs/C8.md` and the C8 change — confirm `parse_history_records()`
   no longer uses a hardcoded upper timestamp bound; verify the new tests
   actually exercise the expiry failure mode (a record timestamped after the
   old 0x6AF60000 boundary must parse).
```
