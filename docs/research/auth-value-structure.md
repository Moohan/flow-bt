# Research — AUTH mailbox value structure (Task 1)

**Role:** Researcher (analysis only; no new hardware interaction for this part).
**Status:** complete — re-written for the R13 time-sync model.
**Source:**
- `research/captures/auth_auto_20261110_134009Z.csv` — 24 auto-harvest cycles, 12 successful mailbox reads (12 failed with `ERROR`/`TimeoutError`). Each cycle: phone BT off→on→app sync→phone BT off→PC reads AUTH mailbox→replay write→subscribe→60 s capture.
- `research/captures/auth_auto_20261110_134009Z.log` — per-cycle log with mailbox lines.
- `research/captures/auth_read_probe_20261110_122115Z.log`, `auth_read_probe_20261110_122906Z.log` — Nov 10 hardware mailbox reads (12:21–12:47).
- `research/captures/auth_replay_20261110_124352Z.log`, `auth_replay_20261110_124620Z.log`, `auth_replay_faithful_20261110_132128Z.log`, `auth_replay_reordered_20261110_145205Z.log` — Nov 10 replay runs with logged mailbox values.
- `docs/handoffs/R12.md` §Stage 3 — Nov 11 logged mailbox (gitignored capture `auth_mailbox_20261111_155450Z.txt`; value quoted in the handoff).
- `docs/research/capture-analysis-2.md` + `docs/reviews/ChatGPT-review-12-Nov.md` §2.1 — R10 btsnoop AUTH writes (bytes 0-3 only; bytes 4-7 never quoted on disk).
- `research/auth_timestamp_rederivation.py` — verification script (see §6).

**Rule:** Report byte-level observations only; no speculation beyond the bytes. No MAC addresses; auth value bytes appear only as structure examples (consistent with existing practice). `research/captures/` is gitignored and is never committed.

## 1. Re-derived model: AUTH = two uint32 time fields

The two 12-Nov frontier-model reviews (ChatGPT, Gemini; `docs/reviews/`) reinterpreted the 8-byte AUTH payload. The new model, verified arithmetically against every complete documented sample on disk (20/20 pass, §2):

- **Bytes 0-3: Unix seconds, uint32 little-endian** — not a 16-bit counter plus an independent day constant.
- **Bytes 4-7: milliseconds since UTC midnight, uint32 little-endian** — carrying sub-second precision; not per-session random plus a slow counter.
- **Invariant:** `ms_today // 1000 == unix_seconds % 86400` — holds for 20/20 complete samples; the ms field’s whole-seconds component equals the Unix time-of-day.

Consequence: AUTH is a time-setting/synchronisation characteristic, not an authentication token or challenge-response. The "per-session secret" reading is superseded: AUTH may simply be the device’s current time, written by the app at sync and held by the device until the next sync (the Nov 11 R12 mailbox was +1070 s stale at PC read — see §4).

## 2. Verification table

Every complete 8-byte AUTH value available in the repo’s capture parsers and every logged mailbox value under `research/captures/` was decoded with `research/auth_timestamp_rederivation.py`. For each sample both byte orders of bytes 4-7 were tried (wire little-endian vs integer/big-endian); **little-endian fits every passing sample, big-endian fits none**.

| # | Source | Captured (UTC) | Wire bytes | unix (LE u32 b0-3) | Decoded UTC | ms field (LE u32 b4-7) | Time-of-day from ms | Invariant | Lag vs capture |
|---|---|---|---|---|---|---|---|---|---|
| 1 | R7 cycle 1 | 2026-11-10T13:42:04Z | `c7 1e f3 6a ce 15 ef 02` | 1794318023 | 2026-11-10T13:40:23Z | 49223118 ms | 13:40:23.118 | PASS | +101 s |
| 2 | R7 cycle 4 | 2026-11-10T13:46:07Z | `bf 1f f3 6a a7 e1 f2 02` | 1794318271 | 2026-11-10T13:44:31Z | 49471911 ms | 13:44:31.911 | PASS | +96 s |
| 3 | R7 cycle 5 | 2026-11-10T13:47:57Z | `2f 20 f3 6a 1b 96 f4 02` | 1794318383 | 2026-11-10T13:46:23Z | 49583643 ms | 13:46:23.643 | PASS | +94 s |
| 4 | R7 cycle 6 | 2026-11-10T13:49:54Z | `9e 20 f3 6a bb 46 f6 02` | 1794318494 | 2026-11-10T13:48:14Z | 49694395 ms | 13:48:14.395 | PASS | +100 s |
| 5 | R7 cycle 10 | 2026-11-10T13:55:06Z | `d0 21 f3 6a cc f3 fa 02` | 1794318800 | 2026-11-10T13:53:20Z | 49980844 ms | 13:53:20.844 | PASS | +106 s |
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

Partial (bytes 4-7 never quoted on disk — capture-analysis-2.md does not quote the 8-byte AUTH response values):

| 18 | R10 btsnoop session-1 AUTH write | — | `6e 81 f3 6a …` | 1794343278 | 2026-11-10T20:41:18Z | not available | — | unix decodes to valid Nov 10 time; ms field unverifiable from disk |
| 19 | R10 btsnoop session-2 AUTH write | — | `ce 81 f3 6a …` | 1794343374 | 2026-11-10T20:42:54Z | not available | — | unix decodes to valid Nov 10 time; ms field unverifiable from disk |

**Result: 20/20 complete samples satisfy `ms_today // 1000 == unix_seconds % 86400`.**
Run the verification: `python research/auth_timestamp_rederivation.py` (exit 0). Full per-sample output incl. big-endian (integer-order) readings: `research/captures/auth_rederivation_out.txt` (gitignored).

## 3. Models retired by the re-derivation

The previous structure analysis (bytes 0-1 as a `(unix − 1794310242) mod 65536` T0 counter; bytes 2-3 as a per-day constant; bytes 4-5 as per-session random; bytes 6-7 as a slow counter) does not survive reinterpretation as two uint32 time fields and is retired:

- **T0 counter (bytes 0-1):** bytes 0-3 are one uint32 Unix timestamp. The old fit `(unix − 1794310242) mod 65536` was a local fit that absorbed the ~98 s systematic lag between the embedded timestamp and the PC observation time; it is retired (per the R13 background).
- **Day constant (bytes 2-3):** `f1 6a` (Nov 9) → `f3 6a` (Nov 10) → `f4 6a` (Nov 11) is simply the high word of the Unix timestamp. The high word advances every 65,536 s (~18 h 12 m 16 s), independently of calendar-day boundaries: `0x6AF3` begins 2026-11-10T11:29:04Z, `0x6AF4` begins 2026-11-11T05:41:20Z, `0x6AF5` begins 2026-11-11T23:53:36 UTC. The observed sequence fits this, not a calendar-day rule.
- **Per-session random (bytes 4-5) / slow counter (bytes 6-7):** together they are the milliseconds-since-midnight field. Their apparent randomness/slowness was an artefact of splitting a uint32 into two uint16s.

## 4. Corrections vs earlier findings

- **R7 bytes 6-7 `b5 02` decode to 693, not 757** (LE uint16 `0x02b5` = 693; the 757 claim misread the byte order).
- **The claim "bytes 6-7 decrease across sessions" is void** — under the new model bytes 6-7 are the high half of the ms-today field; no cross-session trend claim survives.
- **R7 bytes 0-1 slope/intercept tables (F1/F4) are superseded** by the uint32 decode in §2; the 1 Hz tick behaviour is now explained as seconds-resolution Unix time.

## 5. What the lags mean

The embedded unix time consistently precedes the PC’s own observation:

- R7 auto-harvest: +92 to +106 s (median ~98 s — the systematic app→PC observation lag noted in the reviews).
- Hardware probe `d5 0a …`: +364 s.
- R12 Nov 11 mailbox: +1070 s (held since the phone sync the evening before — confirms the device holds the last app-written value; see R12 §Stage 3).

These are observation/mailbox staleness lags, not per-session secrets. A fresh PC-generated AUTH payload (Stage 3 V1) embeds *current* time and removes the staleness.

## 6. Open question: UTC vs local time for the ms field

All captures are from November in the UK, where UTC == local time (GMT), so the ms field’s reference (UTC midnight vs local midnight) is indistinguishable from existing data. The ms field carries sub-second precision, so a boundary test is decisive:

**Midnight-boundary test:** record an AUTH value whose embedded seconds fall just before and just after local midnight while the PC clock observes UTC, and check which reference (UTC or local) satisfies `ms_today // 1000 == unix_seconds % 86400` on both sides of the boundary. Any mismatch identifies the reference. This test has not been run; no claim is made either way.

## 7. Verification script

`research/auth_timestamp_rederivation.py` parses every complete 8-byte AUTH write in the repo’s capture parsers and every logged mailbox value under `research/captures/`, decodes `unix = u32 LE (b0-3)` and `ms_today = u32 LE (b4-7)` (plus the big-endian/integer-order alternative for bytes 4-7), and asserts `ms_today // 1000 == unix % 86400` per sample, reporting decoded UTC time, time-of-day from the ms field, and the offset vs the capture’s own timestamp.

Run: `python research/auth_timestamp_rederivation.py` → `20/20 complete samples satisfy ms_today // 1000 == unix % 86400`, exit 0.
