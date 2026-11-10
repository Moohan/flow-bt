# Handoff — Overnight shift 2026-11-05 → 2026-11-06

## Summary

The Flow 2 sensor (E4:3D:7F:05:7C:FA) was in range all night. I ran hardware probes directly (new overnight rule) against real hardware. R2 is **RESOLVED** (live data now receivable). R3 remains **BLOCKED** (no single-connection layout produces history notifications).

All probe logs are saved under `research/captures/logs/` (gitignored).

---

## R2 — Record live stream packets

### What was attempted

Ran `research/live_stream.py` against the device in 3 attempts. The original probe wrote `01 05 00` once and waited ~1s for a DATA notification — it got **zero notifications** (attempt 1, 15s window).

### Fix applied (based on capture-analysis §7 ground truth)

The Wireshark capture shows the app's live cycle is:

1. Device sends unsolicited `05 XX 00` indication on COMMAND (stream-start)
2. App polls `01 05 00` on COMMAND → DATA notification ~300ms later
3. ACTIVATE `0x02` is keep-alive only, NOT the stream trigger

The probe was fixed to:

1. Subscribe to DATA notifications **and** COMMAND indications (CCCD `02 00`)
2. Wait for `05 XX 00` stream-start indication (8s timeout)
3. Poll `01 05 00` once, then every ~3s
4. ACTIVATE `0x02` keep-alive every ~5s

### Pass/fail per attempt

| Attempt | Duration | Result | Evidence |
|---------|----------|--------|----------|
| 1 | 15s | FAIL — 0 notifications | `live_probe_attempt1_20261105_165653Z.log`: trigger sent, no DATA within 1s |
| 2 | 20s | **PASS — 1 notification** | `live_probe_attempt2_20261105_165924Z.log`: poll → 7-byte `01 02 00 80 3a 00 00` in 67ms, type=0x01 |
| 3 | 25s | **PASS — 1 notification** | `live_probe_attempt3_20261105_170053Z.log`: poll → 7-byte `01 02 00 00 3c 00 00` in 187ms, type=0x01 |

### Key findings

- **Live data IS receivable**: polling `01 05 00` produces 7-byte DATA notifications with type byte `0x01` at offset 0 (matches capture-analysis §7).
- No `05 XX 00` stream-start indication was ever observed on this device — polling `01 05 00` works without it.
- Only 1 notification per run despite polling every 3s — subsequent polls produce nothing. Device may measure on demand or need different conditions.
- Notification size is 7 bytes (not 3 or 20 as previously hypothesized). Layout: `01 02 00 XX XX 00 00` — field offsets/units unresolved (left to R4/C3).
- ACTIVATE `0x02` is keep-alive only (confirmed: notifications come from `01 05 00` polls, not ACTIVATE).

### Files touched

- `research/live_stream.py` — modified: subscribe to COMMAND indications, poll loop, stream-start detection
- `research/captures/logs/` — 6 log/fixture files (3 attempts)
- `tests/fixtures/live_*.hex` / `live_probe_*.log` — latest attempt outputs

---

## R3 — Capture full history download

### What was attempted

The capture-analysis (§7) says history bulk in the official app capture uses a **second concurrent BLE connection** (phone writes `d6 29 00` Write Commands, device streams `da 98 00` 3-byte records). For single-connection, it suggests writing `01 05 00` repeatedly — but this is explicitly **unverified**.

I ran `research/history_download.py` (modified to subscribe to all notifiable characteristics + poll repeatedly) in 3 layout attempts:

### Pass/fail per layout

| Layout | Subscriptions | Command sequence | Duration | Result |
|--------|--------------|------------------- |----------|--------|
| 1 (baseline, pre-existing) | DATA only | Single `01 05 00` | 90s | **0 notifications** (previously documented in R3.md) |
| 2 (overnight) | DATA + COMMAND indicate | Repeated `01 05 00` every 5s | 15s | **0 notifications** |
| 3 (overnight) | All 6 notifiable/indicate (DATA, Battery, 30390501/02/11/12) | Repeated `01 05 00` + `0x03` every 5s | 15s | **0 notifications** |

Logs: `research/captures/logs/history_20261105_170347Z.hex`, `history_20261105_170505Z.hex`

### Conclusion

**None of the 3 single-connection layouts produce history notifications.** `01 05 00` reliably produces live DATA notifications (R2) but never history data. The capture-analysis §7 states history bulk likely needs a second concurrent connection whose single-connection trigger is undetermined (H5 killed).

`0x03` write to COMMAND is proven safe (ACKed in capture, frames 1265-1274) but produces no history data either.

---

## Evidence index

| File | Description |
|------|------------- |
| `research/captures/logs/live_probe_attempt1_20261105_165653Z.log` | R2 attempt 1: 0 notifications, trigger failed |
| `research/captures/logs/live_probe_attempt2_20261105_165924Z.log` | R2 attempt 2: 1 notification, `01 02 00 80 3a 00 00`, 67ms latency |
| `research/captures/logs/live_probe_attempt3_20261105_170053Z.log` | R2 attempt 3: 1 notification, `01 02 00 00 3c 00 00`, 187ms latency |
| `research/captures/logs/history_20261105_170347Z.hex` | R3 layout 2: 0 notifications |
| `research/captures/logs/history_20261105_170505Z.hex` | R3 layout 3: 0 notifications |
| `docs/research/capture-analysis.md` | Ground-truth capture analysis (app live cycle, history bulk on 2nd connection) |
| `docs/research/live-stream.md` | R2 findings (pre-overnight, negative result) |
| `docs/research/history-download.md` | R3 findings (pre-overnight, negative result) |

### Files touched

- `research/history_download.py` — modified: subscribe to all notifiable characteristics, repeated polling with `01 05 00` + `0x03`

---

## R4+ (dependent on R3)

R4 (reverse history record layout), C2 (transport/reassembly), C3 (parsers), C4 (CLI history) are all **blocked on R3** — no history data to parse.

---

## What James needs to do in the morning

1. **Reviewer sign-off**: R2 is in-review awaiting reviewer sign-off. R3 remains blocked — reviewer should confirm the blocked status is appropriate.

2. **R3 unblocking (if desired)**: The capture shows history bulk uses a second concurrent BLE connection with `d6 29 00` Write Commands → `da 98 00` notifications. To unblock R3, determine which characteristic UUID maps to capture handles 0x0020/0x001d and test a second concurrent BleakClient connection. **FORBIDDEN**: Do not send any history-delete or history-ack command until deletion semantics are proven by capture.

3. **Device conditions**: Live stream produced only 1 notification per run despite polling. Consider testing with physical stimulation (move device, blow air near sensor) or longer capture windows.

4. **live_stream.py changes**: The probe was modified per capture-analysis §7. Reviewer should verify before any src/ code builds on it.

5. **Live parser**: C3 can now build a live-packet parser from the 2 captured 7-byte notifications (`live_20261105_165924Z.hex`, `live_20261105_170053Z.hex`).

