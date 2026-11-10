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
