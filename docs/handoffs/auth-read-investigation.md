# Handoff — AUTH read probe (hardware) + app-capture read re-analysis

## What was done

Task 1 (real hardware, this PC's WinRT/bleak 3.0.2 dongle):
- Wrote `research/auth_read_probe.py`: 3 separate connect/disconnect cycles; AUTH
  characteristic read immediately after each connect; cycle 3 also writes the
  static AUTH_KEY (from `src/flow_bt/constants.py`) and re-reads AUTH. All errors
  logged as findings. MAC address taken from CLI only — never in any committed
  file.
- Ran the probe against the Flow 2 (MAC passed on the command line only, not
  recorded anywhere): 3/3 connects succeeded, no pairing (pair() is dead on this
  link — `pair()` FAILED per earlier log).
- Output saved to `research/captures/auth_read_probe_20261110_122115Z.log` and a
  second confirmation run `research/captures/auth_read_probe_20261110_122906Z.log`.

Task 2 (capture re-analysis, no hardware):
- Wrote `research/btsnoop_reads.py` scanning all 3231 records of
  `research/captures/plume_app_full_20261109.btsnoop` for ATT Read Request
  (0x0a), Read Response (0x0b), Read Blob (0x0c/0x0d), Read Multiple
  (0x0e/0x0f), Read By Type (0x08/0x09).
- Output: `research/captures/att_reads_scan.txt` (106 read PDUs; rewritten
  script produces byte-identical output; both scripts ruff-clean).
- Findings written to `docs/research/auth-read-analysis.md`.
- Updated `docs/TASKS.md` (R5 notes: pairing dead; new R6 row, in-review).

## Evidence (byte-level)

Hardware probe (run 1, 12:21Z):
```
cycle 1: AUTH handle=43 props=['read', 'write']
cycle 1: AUTH read OK len=8 hex=d5 0a f3 6a 71 2e a1 02
cycle 2: AUTH read OK len=8 hex=d5 0a f3 6a 71 2e a1 02
cycle 3: AUTH read OK len=8 hex=d5 0a f3 6a 71 2e a1 02
cycle 3: AUTH_KEY write (response=True) accepted by device
cycle 3: AUTH re-read after AUTH_KEY write hex=a5 97 14 69 30 b0 13 03
FINDING: AUTH value is IDENTICAL across connections
FINDING: AUTH value is CHANGED after writing the static AUTH_KEY
```
Run 2 (12:29Z): all 3 pre-reads = `a5 97 14 69 30 b0 13 03` (the value written
in run 1 cycle 3 persisted on the device across disconnects).

Capture re-analysis:
```
AUTH writes detected (to handle 0x002c): 2
  record #01903 t+1634.867s  value=3f c2 f1 6a ...   (truncated: 4 of 8 bytes)
  record #02742 t+1831.872s  value=05 c3 f1 6a ...
Total ATT read PDUs in capture: 106
Reads targeting AUTH handle 0x002c: 0   NONE
```
Read opcodes: 67 x READ_BY_TYPE_REQ, 24 x READ_BY_TYPE_RSP, 15 x READ_RSP;
0 x READ_REQ, 0 x READ_BLOB, 0 x READ_MULTI. All 106 reads fall inside the two
60 s pre-write windows (55 before write #1, 51 before write #2); 0 reads at any
other time. AUTH declaration handle 0x002B is discovered; value handle 0x002C
is never read.

## Conclusion (for the reviewer)

Pairing is not the differentiator: AUTH is readable/writable unpaired with no
insufficient-auth error. The challenge-nonce hypothesis is NOT supported: no
read of the AUTH handle exists in the capture (write-only auth flow), and on
real hardware AUTH returns the last-written value, identical across connections,
persisting across disconnects.

## Files touched

New:
- `research/auth_read_probe.py` (research script, ruff-clean)
- `research/btsnoop_reads.py` (research script, ruff-clean)
- `docs/research/auth-read-analysis.md` (findings)
- `docs/handoffs/auth-read-investigation.md` (this file)
Modified:
- `docs/TASKS.md` (R5 notes updated; R6 row added, in-review)
Gitignored outputs (not committed, contain AUTH values — by design):
- `research/captures/auth_read_probe_20261110_122115Z.log`
- `research/captures/auth_read_probe_20261110_122906Z.log`
- `research/captures/att_reads_scan.txt`

## Review (self-review)

Checklist per 01-workflow.md reviewer gate:

- Critical: none. AUTH handle/offsets verified against capture bytes
  (`12 00 2c ...` WRITE_REQ to 0x002c); no chunk reassembly in this task;
  all BLE exceptions logged as findings, none swallowed; CLI takes MAC so no
  MAC/secret in committed files (verified by grep: neither new committed file
  contains a MAC or AUTH_KEY bytes; AUTH_KEY quoted in the analysis doc is the
  same constant already in src/flow_bt/constants.py).
- Warning: probe logs AUTH values in gitignored captures/ (intended; not
  committed). Capture read bytes 4-7 of per-session auth values unrecoverable
  due to recorder truncation (previously documented in auth_structure_analysis.md).
- Suggestion: none blocking.

Open questions:
- Origin of the persisted AUTH value (`d5 0a f3 6a 71 2e a1 02` seen on fresh
  connect in run 1 — presumably left by the phone app's last session).
- Semantics of per-session write bytes (`3f c2 f1 6a …`, `05 c3 f1 6a …`;
  bytes 2-3 `f1 6a` common, bytes 0-1 vary, bytes 4-7 truncated in capture).

Suggested next tasks:
- Re-scrape the phone capture untruncated (adb HCI snoop) to recover bytes 4-7
  of the per-session auth values (see fallback_recommendation.md option a).
- With auth flow understood as write-only + persistent, attempt history fetch
  (0x06 to COMMAND) using the persisted AUTH value on this PC's dongle.

Reviewer sign-off: pending (no reviewer chat available in this session; handoff
written for review).