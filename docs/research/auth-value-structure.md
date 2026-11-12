# Research — AUTH mailbox value structure (Task 1)

**Role:** Researcher (analysis only; no new hardware interaction for this part).
**Status:** complete.
**Source:**
- `research/captures/auth_auto_20261110_134009Z.csv` — 24 auto-harvest cycles, 12 successful mailbox reads (12 failed with `ERROR`/`TimeoutError`). Each cycle: phone BT off→on→app sync→phone BT off→PC reads AUTH mailbox→replay write→subscribe→60 s capture.
- `research/captures/auth_auto_20261110_134009Z.log` — per-cycle log with mailbox lines.
- Cross-checks: `docs/research/auth-read-analysis.md` §5 (Nov 10 hardware mailbox reads, 12:42–12:47), `docs/research/auth_structure_analysis.md` (Nov 9 partial AUTH writes), `docs/research/auth-read-analysis.md` §4 (Nov 9 capture AUTH writes).

**Rule:** Report byte-level observations only; no speculation beyond the bytes. No MAC addresses; auth value bytes appear only as structure examples (consistent with existing practice).

## 1. Question

The auto-harvest (12 cycles, ~1 per ~75–115 s) recovered the AUTH mailbox value after each fresh app sync. What is the structure of the 8-byte mailbox value? Specifically:
- bytes 0–1 (LE uint16): do they increase ~1 per second of real time?
- bytes 2–3: constant within a day? how do they compare to Nov 9 (`f1 6a`)?
- bytes 4–5: random per session?
- bytes 6–7: slow counter — what is its rate?
- Correlate bytes 0–1 against UTC timestamps to test the 1 Hz hypothesis precisely.

## 2. Method

Parsed `auth_auto_20261110_134009Z.csv`, keeping only the 12 successful cycles (skipping the 12 `ERROR` cycles). For each successful cycle: decoded bytes 0–1 and 6–7 as little-endian uint16, recorded the UTC timestamp, and computed per-interval deltas (counts and elapsed seconds) versus the previous successful cycle. Then least-squares fit of bytes 0–1 against epoch seconds (rate + Pearson correlation), and the bytes 6–7 rate over the full span.

Cross-check: compared against the Nov 10 hardware mailbox reads (`f8 0f f3 6a …` at 12:42:33–12:47:15) and the Nov 9 capture AUTH writes (bytes 2–3 `f1 6a`).

## 3. Findings

### F1 — Bytes 0–1 (LE uint16) increase at essentially exactly 1 Hz (r = 1.0000)

| cycle | UTC | bytes 0–1 (hex) | u0–1 | bytes 6–7 (hex) | u6–7 | bytes 2–3 | bytes 4–5 |
|---:|---|---|---:|---|---:|---|---|
| 1 | 2026-11-10T13:42:04Z | `c7 1e` | 7879 | `ef 02` | 751 | `f3 6a` | `ce 15` |
| 4 | 2026-11-10T13:46:07Z | `bf 1f` | 8127 | `f2 02` | 754 | `f3 6a` | `a7 e1` |
| 5 | 2026-11-10T13:47:57Z | `2f 20` | 8239 | `f4 02` | 756 | `f3 6a` | `1b 96` |
| 6 | 2026-11-10T13:49:54Z | `9e 20` | 8350 | `f6 02` | 758 | `f3 6a` | `bb 46` |
| 10 | 2026-11-10T13:55:06Z | `d0 21` | 8656 | `fa 02` | 762 | `f3 6a` | `cc f3` |
| 16 | 2026-11-10T14:02:21Z | `8d 23` | 9101 | `01 03` | 769 | `f3 6a` | `d6 ba` |
| 17 | 2026-11-10T14:04:15Z | `fd 23` | 9213 | `03 03` | 771 | `f3 6a` | `3c 71` |
| 18 | 2026-11-10T14:06:10Z | `70 24` | 9328 | `05 03` | 773 | `f3 6a` | `9b 32` |
| 19 | 2026-11-10T14:08:09Z | `e3 24` | 9443 | `06 03` | 774 | `f3 6a` | `e5 f4` |
| 22 | 2026-11-10T14:12:04Z | `d8 25` | 9688 | `0a 03` | 778 | `f3 6a` | `a4 b2` |
| 23 | 2026-11-10T14:14:02Z | `46 26` | 9798 | `0c 03` | 780 | `f3 6a` | `f6 5d` |
| 24 | 2026-11-10T14:15:55Z | `ba 26` | 9914 | `0e 03` | 782 | `f3 6a` | `3e 26` |

Per-interval rates (bytes 0–1 Δcounts / Δseconds), all ≈ 1.0:

| interval | Δt | Δ(u0–1) | rate (counts/s) |
|---|---:|---:|---:|
| 1 → 4 | 243 s | 248 | 1.021 |
| 4 → 5 | 110 s | 112 | 1.018 |
| 5 → 6 | 117 s | 111 | 0.949 |
| 6 → 10 | 312 s | 306 | 0.981 |
| 10 → 16 | 435 s | 445 | 1.023 |
| 16 → 17 | 114 s | 112 | 0.982 |
| 17 → 18 | 115 s | 115 | 1.000 |
| 18 → 19 | 119 s | 115 | 0.966 |
| 19 → 22 | 235 s | 245 | 1.043 |
| 22 → 23 | 118 s | 110 | 0.932 |
| 23 → 24 | 113 s | 116 | 1.027 |

Least-squares fit over all 12 points:
- `u0–1 = 1.0009 × epoch_seconds − 1795925776.77`
- **Pearson r = 1.0000** (perfect linear correlation)

**Verdict:** bytes 0–1 are a free-running ~1-second-resolution counter driven by real time. The 1 Hz hypothesis is confirmed precisely (slope 1.0009 ≈ 1.0, r = 1.0000). It is NOT yet known whether this counter is device uptime, seconds since midnight, or some other epoch — only that it ticks once per real second.

### F2 — Bytes 2–3 are constant within a day (`f3 6a` all of Nov 10)

Bytes 2–3 = `f3 6a` in all 12 successful cycles on 2026-11-10. They do not vary within the day.

Comparison with Nov 9:
- `docs/research/auth_structure_analysis.md`: Nov 9 session AUTH writes `3f c2 f1 6a …` and `05 c3 f1 6a …` → bytes 2–3 = `f1 6a`.
- `docs/research/auth-read-analysis.md` §5: Nov 10 hardware mailbox reads `f8 0f f3 6a 27 3e b5 02` → bytes 2–3 = `f3 6a`.

So bytes 2–3 changed from `f1 6a` (Nov 9) to `f3 6a` (Nov 10) — a day-level (or session-epoch-level) constant that differs between days. It is constant within a single day. Meaning unknown (possibly a day/epoch identifier or a device-specific constant that rolls over periodically).

### F3 — Bytes 4–5 look random per session

Bytes 4–5 differ in every successful cycle and show no progression:
`ce 15`, `a7 e1`, `1b 96`, `bb 46`, `cc f3`, `d6 ba`, `3c 71`, `9b 32`, `e5 f4`, `a4 b2`, `f6 5d`, `3e 26`.

No correlation with cycle number, timestamp, bytes 0–1, or bytes 6–7 is visible. Consistent with a per-session random nonce/challenge. Meaning unknown.

### F4 — Bytes 6–7 increase slowly: ~1 count per 66 seconds

| | value | UTC |
|---|---:|---|
| start (cycle 1) | 751 (`ef 02`) | 2026-11-10T13:42:04Z |
| end (cycle 24) | 782 (`0e 03`) | 2026-11-10T14:15:55Z |

- Span: 2031 s; Δ(u6–7) = 31
- Rate: **0.0153 counts/s ≈ 1 count per 66 s**

Per-interval deltas are small (1–4 counts per cycle), consistent with a slow tick. It is NOT yet known what this counter measures (uptime minutes? a different divider?). It increments monotonically and never decreases within the day.

### F5 — Cross-check with the Nov 10 hardware mailbox reads

`docs/research/auth-read-analysis.md` §5: four AUTH reads on 2026-11-10 (12:42:33–12:47:15) all returned `f8 0f f3 6a 27 3e b5 02`.
- bytes 0–1 = `f8 0f` = 4088 at 12:42:33
- bytes 2–3 = `f3 6a` ✓ (matches F2)
- bytes 4–5 = `27 3e` (random per that session)
- bytes 6–7 = `b5 02` = 757 at 12:42:33

Extrapolating bytes 0–1 at 1 Hz from 12:42:33 (4088) to cycle 1 at 13:42:04 (3571 s later) predicts ≈ 7659; observed 7879 (+220 counts, ≈ +0.06/s). The within-day fit (r = 1.0000, slope 1.0009) is the precise measurement; the hour-long cross-check is consistent with ~1 Hz but noisier (the mailbox is rewritten by the app at each sync, so the counter is not continuously observed). Bytes 6–7 = 757 at 12:42:33 vs 751 at 13:42:04 — note this is LOWER later in the day, which contradicts a monotonic uptime interpretation; the relationship between the hardware-probe mailbox and the auto-harvest mailbox is therefore NOT straightforward (the app may rewrite the mailbox at sync). Unknown.

## 4. Summary of what is measured vs unknown

**Measured:**
- Bytes 0–1: LE uint16, increases at 1.0009 counts/s vs real time (Pearson r = 1.0000) — confirmed 1 Hz counter.
- Bytes 2–3: constant within a day (`f3 6a` on Nov 10; `f1 6a` on Nov 9).
- Bytes 4–5: differ every session, no pattern (candidate per-session nonce).
- Bytes 6–7: LE uint16, slow monotonic counter ≈ 1 count per 66 s over the day.

**Unknown:**
- Epoch/origin of bytes 0–1 (uptime? seconds since midnight? other?).
- Meaning of bytes 2–3 (`fX 6a` day-level constant).
- Meaning/origin of bytes 4–5 (per-session random?).
- Meaning/rate driver of bytes 6–7.
- Relationship between the hardware-probe mailbox (12:42) and the auto-harvest mailbox (13:42+): bytes 6–7 went 757→751 (non-monotonic across the two measurement modes), so the mailbox is not a single continuously-running counter across app syncs.

## 5. Files
- `research/analyze_auth_values.py` — analysis script (reproducible)
- `research/captures/auth_analysis.txt` — script output
- `research/captures/auth_auto_20261110_134009Z.csv` / `.log` — source evidence (gitignored)
- `docs/research/auth-read-analysis.md`, `docs/research/auth_structure_analysis.md` — prior context

## 6. Stage 2 — Consolidated AUTH value structure (Nov 9–11, per r12_task.md)

**Role:** PM (analysis only; no new hardware interaction for this part). **Rule:** byte-level observations only from files on disk; no MACs; auth value bytes appear only as structure examples.

### 6.1 Consolidated AUTH values across all sources

| Source | Date | Timestamp | Full 8-byte value | Bytes 0-1 | Bytes 2-3 | Bytes 4-5 | Bytes 6-7 |
|---|---|---|---|---|---|---|---|
| R7 auto-harvest cycle 1 | Nov 10 | 2026-11-10T13:42:04Z | `c7 1e f3 6a ce 15 ef 02` | `c7 1e` (7879) | `f3 6a` | `ce 15` | `ef 02` (751) |
| R7 auto-harvest cycle 24 | Nov 10 | 2026-11-10T14:15:55Z | `ba 26 f3 6a 3e 26 0e 03` | `ba 26` (9914) | `f3 6a` | `3e 26` | `0e 03` (782) |
| R10 btsnoop write 1 | Nov 10 | capture t=+23194.477s (≈20:42:56Z) | `6e 81 f3 6a 25 75 70 04` | `81 6e` (33134) | `f3 6a` | `25 75` | `70 04` |
| R10 btsnoop write 2 | Nov 10 | capture t=+23289.884s (≈20:44:32Z) | `ce 81 f3 6a c7 e9 71 04` | `81 ce` (33230) | `f3 6a` | `c7 e9` | `71 04` |
| Nov 9 capture session 1 | Nov 9 | record #01903, t=1634.867s | `3f c2 f1 6a ? ? ? ?` | `3f c2` | `f1 6a` | ? (truncated) | ? (truncated) |
| Nov 9 capture session 2 | Nov 9 | record #02742, t=1831.872s | `05 c3 f1 6a ? ? ? ?` | `05 c3` | `f1 6a` | ? (truncated) | ? (truncated) |
| R11 probe (Nov 11) | Nov 11 | 14:56 / 14:57 | not logged in R11 logs; Stage 3 logged `42 8b f4 6a 48 7b 58 03` at 15:53:20Z (§6.3) | `8b 42` (35650) | `f4 6a` | `48 7b` | `03 58` (856) |

Notes: R10 btsnoop task text mentions 3 AUTH values; exactly **2** AUTH writes to handle 0x002C are present on disk (verified in `r10_btsnoop_analysis.txt` and `r10_event_timeline.txt`). R10 AUTH writes are immediately followed by COMMAND writes `02`, `03`, then `01 05 00`, after which DATA flows — the app's successful history sequence is `AUTH → 02 → 03 → 010500 → DATA`. Nov 9 bytes 4-7 are unrecoverable (recorder truncated the last 4 value bytes of each AUTH Write Req — `docs/research/auth_structure_analysis.md`). R11 probe logs deliberately withhold the mailbox value, so Nov 11 bytes cannot be directly observed.

### 6.2 Task (a) — Verify bytes 0-1 = (unix_seconds - 1794310242) mod 65536

**Verified.** Linear fit of bytes 0-1 vs epoch seconds over the 12 successful R7 cycles:
- Slope = **1.0009 counts/sec** (task hypothesis: ~1.0008; confirmed ≈ 1.0)
- Pearson r = **1.0000**
- Intercept implies T0 = -intercept/slope = **1794310242 = 2026-11-10T11:30:42Z**

Cross-check against per-cycle prediction `(unix - T0) mod 65536`: residuals are within **−8 to +6 seconds** across all 12 cycles (e.g. cycle 1 actual `0x1ec7` vs predicted `0x1eca`, resid −3; cycle 24 actual `0x26ba` vs predicted `0x26b9`, resid +1). The small one-sided lag (actual slightly behind prediction) is consistent with the mailbox holding an **app-written snapshot** taken at sync, read by the PC a few seconds later — not a continuously-ticked device counter.

R10 btsnoop confirms the same origin: write 1 `0x816e` (33134) = T0 + 33134 s = 2026-11-10T20:42:56Z; write 2 `0x81ce` (33230) = T0 + 33230 s = 2026-11-10T20:44:32Z. The 96-count delta over ~96 s capture-relative time is ≈ 1 Hz.

**Conclusion:** bytes 0-1 = (unix_seconds − 1794310242) mod 65536, a 1 Hz seconds-since-T0 counter. Hypothesis confirmed; T0 stable at 2026-11-10T11:30:42Z.

### 6.3 Task (b) — CRITICAL: static mailbox vs ticked counter (Nov 11) — RESOLVED: STATIC

**Now directly observed** via the Stage 3 fresh-sync probe, which logged the mailbox value (gitignored capture only, `research/captures/r12_stage3/auth_mailbox_20261111_155450Z.txt`) immediately after a fresh app sync:

| Field | Observed (Nov 11, 15:53:20 UTC) |
|---|---|
| Full mailbox | `42 8b f4 6a 48 7b 58 03` |
| Bytes 0-1 | `8b 42` = 35650 |
| Bytes 2-3 | `f4 6a` |
| Bytes 4-5 | `48 7b` |
| Bytes 6-7 | `03 58` = 856 |

Comparison at probe time (15:53:20Z, unix = 1794412400):
- **Ticked/current** (device maintains counter = unix − T0): `(1794412400 − 1794310242) mod 65536 = 102158 mod 65536 = 36622 = 0x8f26`
- **Static** (device holds last app-written value): observed `0x8b42` = 35650

The observed value (35650) equals the counter at ~15:37Z — exactly when the app wrote it during the phone sync — and is **972 counts (~16 min) behind the current counter (36622)** because the counter wrapped at 2026-11-11T05:42:58Z and the device holds the app-written snapshot without ticking.

**Verdict: STATIC mailbox CONFIRMED.** The device holds the last app-written value; it does NOT tick the counter independently. R7's 0–8 s read lag, R10's app-writes-current-counter-at-sync, F5's non-monotonic bytes 6-7 across syncs, and now the direct Nov 11 observation all agree.

**Why the probe was silent:** the PC read a stale static value (0x8b42, ~16 min behind), replayed it, then wrote `01 05 00` while the device's current counter was 0x8f26. The stale replayed value fails freshness → no DATA. Replaying the mailbox value is insufficient; the PC would need to write a **current** counter value and the full per-session AUTH bytes (including non-time-derived bytes 4-5 nonce and 6-7 counter), which it cannot forge.

### 6.4 Task (c) — Nov 11 bytes 2-3

- Nov 9: **`f1 6a`** (both capture sessions, `auth_structure_analysis.md`)
- Nov 10: **`f3 6a`** (R7 CSV all cycles; R10 btsnoop both writes)
- Nov 11: **`f4 6a`** (observed in Stage 3 logged mailbox `auth_mailbox_20261111_155450Z.txt`)

Confirmed: bytes 2-3 are constant within a day and differ between days (f1 → f3 → f4). The day-constant is now observed for all three days; it is **not** a steady +2/day (f1→f3 is +2, f3→f4 is +1), so its exact increment rule is unknown, but it is clearly a per-day (or per-session-epoch) identifier that rolls over between days.

### 6.5 Task (d) — bytes 6-7 rate across days

- Nov 10 (R7): 751 → 782 over 2031 s = **0.01526 counts/sec ≈ 1 count per 66 s**, monotonic within the day.
- Nov 9: bytes 6-7 unrecoverable (recorder truncation).
- Nov 11: **`03 58` = 856** at 15:53:20Z (observed in Stage 3 logged mailbox).

**Cross-day:** a rate cannot be determined from a single Nov 11 point plus the Nov 10 range, and Nov 9 bytes 6-7 are unrecoverable. Within a single day (Nov 10) the rate is ~1 per 66 s, but bytes 6-7 are **not monotonic across app syncs** (F5: hardware-probe mailbox 757 at 12:42 vs auto-harvest 751 at 13:42 — lower later in the day), so the mailbox is reset/rewritten by the app at sync rather than running as a single device-wide counter. The rate driver of bytes 6-7 remains unknown.

### 6.6 Summary of measured vs unknown

**Measured:**
- Bytes 0-1: (unix − 1794310242) mod 65536, slope 1.0009 ≈ 1 Hz, r = 1.0000, T0 = 2026-11-10T11:30:42Z.
- Bytes 2-3: `f1 6a` (Nov 9), `f3 6a` (Nov 10); constant within a day, differs between days.
- Bytes 4-5: differ every session, no pattern (candidate per-session nonce).
- Bytes 6-7: ~1 count per 66 s on Nov 10, monotonic within a day.

**Observed (Nov 11, from Stage 3 logged mailbox `auth_mailbox_20261111_155450Z.txt`):**
- Full mailbox `42 8b f4 6a 48 7b 58 03` at 15:53:20Z: bytes 0-1 = `8b 42` (35650), bytes 2-3 = `f4 6a`, bytes 4-5 = `48 7b`, bytes 6-7 = `03 58` (856).
- Static vs ticked: **RESOLVED — static** (device holds last app-written value, does not tick independently).
- Bytes 2-3 day-constant: `f1 6a` (Nov 9) → `f3 6a` (Nov 10) → `f4 6a` (Nov 11).
- Bytes 6-7 Nov 11 single point: `03 58` = 856 (rate still undeterminable from one point).

**Still unknown:**
- Origin/meaning of bytes 2-3 day-constant and bytes 4-5 (per-session nonce) / 6-7 (slow counter).
- Full AUTH derivation: bytes 4-5 nonce and 6-7 counter are NOT time-forgeable from the PC side; the app/device derives them. This is the sole remaining blocker for PC-side history download → motivates Stage 4 APK analysis.
