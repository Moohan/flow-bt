# Research R2 — Flow 2 live stream packet capture (negative result)

**Status:** write-up complete; result NEGATIVE — zero live DATA notifications captured under any tested condition. Task R2 moved to `blocked` in docs/TASKS.md (see docs/handoffs/R2.md).
**Device under test:** Flow 2, real hardware, Linux Bluetooth adapter + bleak. Device address passed as a CLI argument only — **not recorded in any fixture and not documented here**.
**Script:** `research/live_stream.py` (reproducible: `python research/live_stream.py <device_address> [capture_seconds]`; no MAC is ever hardcoded or written into a fixture)
**Fixtures:** `tests/fixtures/live_20261105_142516Z.hex`, `tests/fixtures/live_20261105_142628Z.hex` — neither contains a real MAC; each records zero notifications.

## Method

Ran `research/live_stream.py` against real Flow 2 hardware in two capture sessions. Each run:
1. Connects (`BleakClient`, 20 s timeout).
2. Discovers services; logs the AUTH (`…0201`), COMMAND (`…0101`), DATA (`…0102`) and Battery (`0x2A19`) characteristics (handles, properties, service).
3. Writes the 8-byte AUTH_KEY to AUTH with `response=True` — the run aborts if this fails.
4. Reads Battery Level `0x2A19` (confirms the read/notify path works).
5. Subscribes to DATA notifications.
6. Phase P1 (≤ 15 s): subscribes to DATA, sends a single ACTIVATE (`0x02`) to COMMAND (`response=True`), writes alternate command bytes `0x01` and `0x03` (`response=True`), captures notifications, no keep-alive.
7. Phase P2 (remainder of the configured window): subscribes to DATA, runs the ACTIVATE keep-alive every ~5 s at the configured `response` mode, writes alternate command bytes `0x01`/`0x03`, captures notifications.
8. Stops notifications, disconnects cleanly, writes the fixture (timestamp, size, hex, one notification per line).

Sessions:

| Session | Keep-alive ACTIVATE response mode | Alt-command probe (0x01 / 0x03) |
|---|---|---|
| 20261105_142516Z | True | Yes |
| 20261105_142628Z | False | Yes |

The script suggests moving the device / blowing air near the sensor during capture in case the Flow 2 only streams while measuring; this physical stimulation was **not** performed (unattended run).

## Findings

### 1. Connection, authentication, subscription — all work
Both runs connected, discovered the custom service characteristics, wrote AUTH_KEY (`response=True`, no exception, run did not abort), and subscribed to DATA notifications without error. (AUTH acceptance independently confirmed in R1.)

### 2. Battery read works
Both fixtures log `# Battery Level: 100% raw=64` — reading `0x2A19` succeeds and returns a plausible value.

### 3. ACTIVATE keep-alive writes are accepted
ACTIVATE (`0x02`) writes to COMMAND succeeded in both `response=True` and `response=False` modes; the keep-alive loop ran for the full Phase P2 window in both sessions with no failures logged.

### 4. Zero live DATA notifications — every condition
Both fixtures contain an empty `--- NOTIFICATIONS ---` section and `# Total notifications captured: 0`. Across P1 + P2, `response=True` and `response=False`, and alternate commands `0x01`/`0x03`, the Flow 2 emitted **no DATA notification payloads at all**.

## Confidence

- Connection / AUTH write / DATA subscription / Battery read / ACTIVATE keep-alive mechanics: **HIGH** — writes returned success, no exceptions, battery read returned a plausible value, fixtures were written cleanly.
- "The Flow 2 emitted no live DATA notifications under these conditions": **HIGH for the observation** (zero packets recorded across two sessions and four command/response combinations).
- "Live streaming does not work / the device is broken": **LOW / UNCONFIRMED** — we can only prove the device emitted nothing under the tested conditions. The cause is undetermined (see UNKNOWNs). No claim is made that the stream capability itself is broken.

## UNKNOWNs (do not guess)

- Why no DATA notifications arrived: device may be idle (not measuring), may require a different command to start sensing/streaming, may stream only on motion/airflow/threshold, or may stream outside our capture windows. **Not determined.** Physical stimulation during capture was not performed.
- Whether alternate commands `0x01` and `0x03` are start-sensing commands or anything else: **not determined** — they were accepted but produced no observable effect.
- Whether AUTH is session-only (re-auth on reconnect) or persists: **not determined** (not exercised in R2).
- Whether history download (`FETCH_HISTORY = 01 05 00`) produces notifications even though the live stream is silent: **not determined** — deferred to R3. This is the most promising next step.
- nRF Connect / Android HCI snoop cross-check: **not performed** — headless environment; bleak is the sole ground truth.

## Files

- `research/live_stream.py` — R2 script (pre-existing; reproduced both sessions; no changes made for this write-up)
- `tests/fixtures/live_20261105_142516Z.hex` — session 20261105_142516Z, keep-alive response=True, alt commands probed, 0 notifications
- `tests/fixtures/live_20261105_142628Z.hex` — session 20261105_142628Z, keep-alive response=False, alt commands probed, 0 notifications
- `docs/research/live-stream.md` — this document
- `docs/handoffs/R2.md` — handoff

## Fixture excerpt (verbatim, session 20261105_142516Z)

```
# R2 LIVE STREAM CAPTURE
# Session: 20261105_142516Z
# Device address: passed via CLI (not recorded in fixture)
# Keep-alive ACTIVATE response mode: True
# Alt-command probe: True

# GATT SERVICES (relevant characteristics)
  CHAR 00002a19-0000-1000-8000-00805f9b34fb handle=32 properties=notify,read svc=0000180f-0000-1000-8000-00805f9b34fb
# Battery Level: 100% raw=64
# PHASE P1: subscribe DATA notify
#   ACTIVATE (0x02) sent response=True
#   Alt command 01 written response=True
#   Alt command 03 written response=True
# PHASE P2: subscribe DATA notify
#   Alt command 01 written response=True
#   Alt command 03 written response=True

--- NOTIFICATIONS ---

# Total notifications captured: 0
# Phases completed: P1 single ACTIVATE no keep-alive; P2 ACTIVATE keep-alive response=True
```

Session 20261105_142628Z is identical except `# Keep-alive ACTIVATE response mode: False` and the final phase line `... keep-alive response=False`. Both fixtures contain no notification lines between `--- NOTIFICATIONS ---` and the total-count line.
