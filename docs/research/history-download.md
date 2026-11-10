# Research R3 — Flow 2 history download capture after `01 05 00` (NEGATIVE result)

**Status:** BLOCKED — `FETCH_HISTORY (01 05 00)` produced **zero DATA notifications** over a 90 s capture window on real hardware, so MTU / framing / end marker / record layout cannot be determined from capture. Task R3 moved to `blocked` in docs/TASKS.md (see docs/handoffs/R3.md). R4 (reverse history record layout) remains blocked on R3.

**Device under test:** Flow 2, real hardware, Bluetooth adapter + bleak. Device address passed as a CLI argument only — **not recorded in any fixture and not documented here**.

**Script:** `research/history_download.py` (reproducible: `python research/history_download.py <device_address> [seconds]`; no MAC is ever hardcoded or written into a fixture)

**Fixture:** `tests/fixtures/history_20261105_144752Z.hex` — contains zero notifications; no real MAC or AUTH_KEY inside.

## Method

Ran `research/history_download.py <addr>` on real hardware with the advertising Flow 2. The script:

1. Connects (`BleakClient`, 20 s timeout).
2. Discovers services; locates AUTH (`…0201`), COMMAND (`…0101`), DATA (`…0102`).
3. Writes the 8-byte AUTH_KEY to AUTH with `response=True` — aborts if this fails.
4. Subscribes to DATA notifications (CCCD enabled) **before** sending any history command, so no notification can be missed.
5. Sends `CMD_FETCH_HISTORY` (`01 05 00`) to COMMAND with `response=True` and records the write (timestamp + bytes).
6. Captures every DATA notification (timestamp, size, hex, one per line) for a configurable window (90 s), with an early-stop silence timeout (15 s) that only arms after at least one notification.
7. Stops notifications, disconnects cleanly, writes the fixture.

Because zero notifications arrived, the silence timeout never armed and the full 90 s window elapsed.

## Findings

### 1. Connection, authentication, subscription — all work
The run connected, discovered 10 services, wrote AUTH_KEY (`response=True`, accepted), subscribed to DATA notifications, and wrote `FETCH_HISTORY` (`response=True`, accepted). The link stayed up for the full capture and disconnected cleanly.

### 2. `FETCH_HISTORY (01 05 00)` is accepted but yields no notifications
The command write was recorded in the fixture:

```
# COMMAND WRITE: [2026-11-05T14:46:22.620936+00:00] 01 05 00
```

No `[NOTIFY]` lines were ever produced. Fixture excerpt (verbatim):

```
# R3 HISTORY DOWNLOAD CAPTURE
# Session: 20261105_144752Z
# Device address: passed via CLI (not recorded in fixture)
# Command: FETCH_HISTORY 010500 written to COMMAND …0101 (response=True)
# Keep-alive during download: disabled

# GATT SERVICES (relevant characteristics)
  CHAR 30390101-4e55-4c10-9dce-b654f35fdf99 handle=36 properties=indicate,write svc=30390100-4e55-4c10-9dce-b654f35fdf99
  CHAR 30390102-4e55-4c10-9dce-b654f35fdf99 handle=39 properties=notify svc=30390100-4e55-4c10-9dce-b654f35fdf99
  CHAR 30390201-4e55-4c10-9dce-b654f35fdf99 handle=43 properties=write,read svc=30390200-4e55-4c10-9dce-b654f35fdf99

# COMMAND WRITE: [2026-11-05T14:46:22.620936+00:00] 01 05 00

--- NOTIFICATIONS ---

# Total notifications captured: 0
# Max notification size observed: n/a (no notifications)
# Command write at: 2026-11-05T14:46:22.620936+00:00
# Download ended by: capture window exhausted
# Phases completed: Subscribed to DATA notifications; FETCH_HISTORY 010500 written to COMMAND (response=True)
```

### 3. What could NOT be determined (no data to analyze)
Because zero notifications arrived, none of R3's core unknowns can be answered from capture:

| Question | Result |
|---|---|
| MTU / largest single notification size | Not determined — no notifications observed |
| Whether notifications arrive in chunks | Not determined |
| Framing / end marker | Not determined |
| Record boundaries / total bytes / record count | Not determined |
| Timing between notifications | Not determined |
| How the download ends (end marker vs silence vs disconnect) | Not determined — capture ended by window exhaustion |

This mirrors R2: the Flow 2 is responsive (AUTH, battery read, ACTIVATE writes all work) but emits **no DATA notifications under the tested conditions**, whether for live streaming or for `FETCH_HISTORY`.

## Confidence

- Connection / AUTH write (`response=True`) / DATA subscription / `FETCH_HISTORY` write / clean disconnect: **HIGH** — writes returned success, no exceptions, link stayed up for 90 s, fixture written cleanly.
- "`FETCH_HISTORY (01 05 00)` produced zero DATA notifications over 90 s": **HIGH for the observation** (zero packets recorded, clean capture).
- "The Flow 2 cannot perform a history download / history is broken": **LOW / UNCONFIRMED** — we can only prove the device emitted nothing after this single command sequence under these conditions. The cause is undetermined (see UNKNOWNs). No claim is made that the history capability itself is broken.

## UNKNOWNs (do not guess)

- Whether `FETCH_HISTORY (01 05 00)` produces notifications under *any* conditions (different command sequence, device awake/moving, bonded/paired state, different capture window). **Not determined.**
- MTU / largest notification size. **Not determined.**
- Whether history notifications arrive in chunks (MTU-based reassembly needed?). **Not determined.**
- Whether there is a framing or end marker for the history download. **Not determined.**
- History record boundaries, total bytes, record count. **Not determined.**
- Timing between notifications. **Not determined.**
- Whether AUTH is session-only (re-auth on reconnect) or persists. **Not determined** (carried over from R1/R2).
- nRF Connect / Android HCI snoop cross-check: **not performed** — headless environment; bleak is the sole ground truth.

## Files

- `research/history_download.py` — complete, reproducible R3 script (CLI: `<device_address> [seconds]`, `--silence-timeout`, `--keep-alive-interval`).
- `tests/fixtures/history_20261105_144752Z.hex` — recorded capture (0 notifications; no real MAC or AUTH_KEY inside).
- `docs/research/history-download.md` — this document.
- `docs/handoffs/R3.md` — handoff.
- `docs/TASKS.md` — R3 status moved to `blocked`.

## Suggested next tasks

- **R3 is blocked** — R4 (reverse history record layout) cannot proceed without captured history data.
- To unblock, investigate why the device emits no DATA notifications: try a different start-sensing / history-triggering command sequence, capture with physical stimulation (move device / blow air near sensor), confirm the device is actively measuring, or cross-check with nRF Connect / Android HCI snoop if a mobile device becomes available.
- Only after history notifications are captured: proceed to R4 (record layout), then C1/C2 (replay backend + reassembly).

