# C9 TASK: deslop the codebase, tidy the repo, make the client bombproof

Read `docs/TASKS.md` first. The protocol work is done and verified; this task is quality-only: no protocol changes, no hardware. Every behavioural change must be covered by a test; every removal must be dead code (prove nothing references it).

## STAGE 0 — housekeeping

1. `git status`. Resolve the long-standing pre-existing items: the uncommitted `docs/handoffs/R11.md` modification (review it; if it is a legitimate review addition, commit it; otherwise restore it) and the stray root-level dispatch files (`r*_task.md`, `c7_task.md`, `review_r13_c7_task.md`, etc.). Move the dispatch prompts into `docs/dispatches/` (they are project history) or delete them if duplicates exist there already — your judgement, but the repo root must end up clean.
2. Check `.gitignore` covers: `research/captures/`, `*.csv` outputs, `__pycache__`, dist artifacts. Add anything missing.

## STAGE 1 — code deslop (`src/flow_bt/`)

1. Remove `AUTH_KEY` from `constants.py` and the test assertion that it still exists (`tests/test_auth.py`). It is obsolete and commemorative code is slop; the history lives in git and the docs.
2. Remove the string-matching exception handling in `client.connect()` (`if "Authentication" in str(e)`). It never fires meaningfully. Replace with direct mapping: a failed AUTH write raises `Flow2ConnectionError` (or a new `AuthWriteError` if you add one — with a test).
3. Replace the inline `bytes([0x03])` in `client.connect()` with a named constant (e.g. `CMD_STATUS_PREAMBLE: Final[bytes] = bytes([0x03])`) next to `CMD_ACTIVATE`, with a comment citing the R13 evidence for the preamble.
4. `decode_live_pm_value()`: the 20-byte float32 format was never observed on real hardware (it is from the original synthetic fixtures). Keep it but mark it clearly as legacy/synthetic-only in the docstring, and add a comment in `LIVE_DATA_PACKET_SIZE` — or, if you prefer, move the 20-byte branch behind an explicit `allow_legacy` flag defaulting to False with tests updated. Either is fine; pick one and document it.
5. Type hygiene pass: no bare `Union` where `|` works, no unused imports, docstrings accurate (e.g. `client.py` docstring examples should match current behaviour), no commented-out code anywhere in `src/` or `tests/`.
6. `client.fetch_history()`: the stall/re-request logic is subtle — add a short module-level comment block explaining the state machine (stall → re-request → deadline → silence-end), so the next reader does not have to reverse it.

## STAGE 2 — CLI bombproofing (`src/flow_bt/__main__.py`)

1. `discover`: add `--timeout` (default 20 s; advertising is intermittent and the current default is far too short).
2. Wrap `read` and `history` in friendly error handling: catch `Flow2ConnectionError`/`NotConnectedError`/`BleakError`, print a one-line human message (no traceback), exit code 1. Unexpected exceptions still show the traceback.
3. `history`: print a summary line on success (records parsed, output path, byte count) and validate the output path is writable before connecting (fail fast).
4. Ctrl+C during any command: disconnect cleanly, print "Interrupted.", exit code 130 (the client library already handles this in `read_live`; make `history` behave the same).

## STAGE 3 — docs

1. Rewrite the README to match reality: what the tool does, install, `discover`/`read`/`history` usage with examples, the protocol summary (time-payload AUTH model, `01 05 00` fetch, `06` pagination, 244-byte chunks, record layout pointer), known limitations (pagination cursors opaque; `05` indication semantics undetermined; ms-field UTC-vs-local open), and links into `docs/research/` for the evidence.
2. `docs/research/history-record-layout.md`: add a short "record types → channels: UNMAPPED" note pointing at R14 (the next task) so nobody assumes the type codes are known.

## STAGE 4 — verification and handoff

1. Full test suite passes; `ruff` and `mypy` clean. Test count must not decrease (removals are offset by the new error-handling and CLI tests).
2. Write `docs/handoffs/C9.md` (what changed, what was removed and why it was safe, test counts).
3. Update `docs/TASKS.md`: C9 done.
4. Commit in logical units: `C9: remove dead code and deslop`, `C9: CLI bombproofing`, `C9: README and docs`, `C9: handoff and board update`.
