# AUTH / time synchronisation

**Confidence:** high for the two time fields and the successful positive
control; unknown for the exact firmware validation rules.

Eight bytes, little-endian: unsigned Unix seconds followed by unsigned
milliseconds since midnight. The observed whole-seconds invariant is
`ms_today // 1000 == unix_seconds % 86400`. The official app values include
subseconds. The package builds both fields from the same integer seconds
sample. The field is called AUTH for historical compatibility; a secret
credential is not needed to reproduce the demonstrated history flow.

## Evidence

The table below preserves the complete documented observations from R7,
R6, R9 and R12 (including an old timestamp that was written back to the
mailbox). The old report claimed 20/20 complete log-derived samples, but
only 17 complete rows are actually tabulated; the underlying logs are local
and were not available for this consolidation. Reproduce the visible rows
independently, plus the R13 positive-control vector. Repeated samples are
not independent hardware experiments.

| # | Source | Captured (UTC) | Wire bytes | Unix seconds | Decoded UTC | Milliseconds | Time of day | Invariant | Observation lag |
|---|---|---|---|---:|---|---:|---|---|---|
| 1 | R7 cycle 1 | 2026-11-10T13:42:04Z | `c7 1e f3 6a ce 15 ef 02` | 1794318023 | 2026-11-10T13:40:23Z | 49223118 ms | 13:40:23.118 | PASS | +101 s |
| 2 | R7 cycle 4 | 2026-11-10T13:46:07Z | `bf 1f f3 6a a7 e1 f2 02` | 1794318271 | 2026-11-10T13:44:31Z | 49471911 ms | 13:44:31.911 | PASS | +96 s |
| 3 | R7 cycle 5 | 2026-11-10T13:47:57Z | `2f 20 f3 6a 1b 96 f4 02` | 1794318383 | 2026-11-10T13:46:23Z | 49583643 ms | 13:46:23.643 | PASS | +94 s |
| 4 | R7 cycle 6 | 2026-11-10T13:49:54Z | `9e 20 f3 6a bb 46 f6 02` | 1794318494 | 2026-11-10T13:48:14Z | 49694395 ms | 13:48:14.395 | PASS | +100 s |
| 5 | R7 cycle 10 | 2026-11-10T13:55:06Z | `d0 21 f3 6a cc f3 fa 02` | 1794318800 | 2026-11-10T13:53:20Z | 50000844 ms | 13:53:20.844 | PASS | +106 s |
| 6 | R7 cycle 16 | 2026-11-10T14:02:21Z | `8d 23 f3 6a d6 ba 01 03` | 1794319245 | 2026-11-10T14:00:45Z | 50445014 ms | 14:00:45.014 | PASS | +96 s |
| 7 | R7 cycle 17 | 2026-11-10T14:04:15Z | `fd 23 f3 6a 3c 71 03 03` | 1794319357 | 2026-11-10T14:02:37Z | 50557244 ms | 14:02:37.244 | PASS | +98 s |
| 8 | R7 cycle 18 | 2026-11-10T14:06:10Z | `70 24 f3 6a 9b 32 05 03` | 1794319472 | 2026-11-10T14:04:32Z | 50672283 ms | 14:04:32.283 | PASS | +98 s |
| 9 | R7 cycle 19 | 2026-11-10T14:08:09Z | `e3 24 f3 6a e5 f4 06 03` | 1794319587 | 2026-11-10T14:06:27Z | 50787557 ms | 14:06:27.557 | PASS | +102 s |
| 10 | R7 cycle 22 | 2026-11-10T14:12:04Z | `d8 25 f3 6a a4 b2 0a 03` | 1794319832 | 2026-11-10T14:10:32Z | 51032740 ms | 14:10:32.740 | PASS | +92 s |
| 11 | R7 cycle 23 | 2026-11-10T14:14:02Z | `46 26 f3 6a f6 5d 0c 03` | 1794319942 | 2026-11-10T14:12:22Z | 51142134 ms | 14:12:22.134 | PASS | +100 s |
| 12 | R7 cycle 24 | 2026-11-10T14:15:55Z | `ba 26 f3 6a 3e 26 0e 03` | 1794320058 | 2026-11-10T14:14:18Z | 51258942 ms | 14:14:18.942 | PASS | +97 s |
| 13 | auth_read_probe (Nov 10, 12:21) | 2026-11-10T12:21:20Z | `d5 0a f3 6a 71 2e a1 02` | 1794312917 | 2026-11-10T12:15:17Z | 44117617 ms | 12:15:17.617 | PASS | +364 s |
| 14 | auth_read_probe post-AUTH_KEY-write | 2026-11-10T12:21:36Z | `a5 97 14 69 30 b0 13 03` | 1762957221 | 2025-11-12T14:20:21Z | 51621936 ms | 14:20:21.936 | PASS | decoded ~1 yr before capture |
| 15 | auth_replay (Nov 10, 12:42–13:20) | 2026-11-10T12:42:51Z | `f8 0f f3 6a 27 3e b5 02` | 1794314232 | 2026-11-10T12:37:12Z | 45432359 ms | 12:37:12.359 | PASS | +459 s |
| 16 | auth_replay_reordered (Nov 10, 14:51) | 2026-11-10T14:51:05Z | `ba 26 f3 6a 3e 26 0e 03` | 1794320058 | 2026-11-10T14:14:18Z | 51258942 ms | 14:14:18.942 | PASS | +2207 s (stale replay of cycle-24 value) |
| 17 | R12 Stage 3 logged mailbox (Nov 11) | 2026-11-11T15:53:20Z | `42 8b f4 6a 48 7b 58 03` | 1794411330 | 2026-11-11T15:35:30Z | 56130376 ms | 15:35:30.376 | PASS | +1070 s (stale; held since app sync) |
| 18 | R13 V1 generated time payload | 2026-11-12T11:02:21Z | `bd 9c f5 6a 48 66 5e 02` | 1794481341 | 2026-11-12T11:02:21Z | 39741000 | 11:02:21.000 | PASS | generated, not a mailbox read |

- R6: three separate unpaired connections returned the same mailbox value;
  a write changed the stored value. In the Nov 9 capture there was no
  direct AUTH read or challenge preceding the two writes (record #01903
  and #02742); the recorder lost four bytes of each eight-byte write.
- R7: 12 successful reads in 24 cycles; 12 errors/timeouts. App-to-PC
  observation lags 92–106 seconds. A stale write could be accepted without
  triggering history. Write success is not proof of authentication or sync.
- R12: the mailbox returned a value ~1070 seconds behind observation time,
  consistent with retaining the previous app-written value, not ticking.
- R13: a generated current value, subscribe-first ordering and command
  preamble produced 540 bytes of history. C7 subsequently reported the
  updated package CLI returned the same size and 28 heuristic records.

All 17 tabulated complete historical rows plus the generated R13 vector
satisfy the little-endian invariant; none of their big-endian ms alternatives
fit. Row 5's old decimal milliseconds entry (49980844) was a transcription
error: the wire bytes decode to 50000844.

The old 16-bit counter/epoch/day constant/nonce interpretation is retired:
splitting the timestamp absorbs the observation lag and splitting
milliseconds gives an apparent nonce and slow counter. No new secret or APK
derivation is required for the positive control. See
[failed experiments](dead-ends.md).

## Unresolved

- UTC midnight versus local midnight: every recorded sample was in the UK
  in November, when the two coincide. Capture when the offset is nonzero,
  including a midnight boundary. A GMT-only midnight test cannot distinguish
  them.
- Whether the AUTH write is mandatory, freshness limits, whether internally
  inconsistent fields are rejected, and whether the preamble alone is
  sufficient. R13 V2–V5 were explicitly not executed after V1 succeeded.
- Whether the firmware uses the time value for anything beyond sync; no
  claim about internal security or deletion behaviour follows.

## Reproduce

`python -m research.auth_timestamp_rederivation` checks the documented
complete vectors; the production builder is covered by `tests/test_auth.py`.
Original evidence: [R13 handoff](https://github.com/Moohan/flow-bt/blob/935f6b864d91e06cfc05d1db621fa02a9db5783c/docs/handoffs/R13.md),
[original AUTH table](https://github.com/Moohan/flow-bt/blob/935f6b864d91e06cfc05d1db621fa02a9db5783c/docs/research/auth-value-structure.md).
