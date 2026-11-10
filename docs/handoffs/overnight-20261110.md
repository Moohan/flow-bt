# Handoff — Overnight run 2026-11-09 → 2026-11-10 (Flow 2)

**Role:** Coder/Researcher (autonomous overnight run). **Sensor:** Flow 2 in range and exclusively ours; phone Bluetooth off.
**Hardware:** available — this Windows PC connected successfully ~16:10 on 2026-11-09 (confirmed by research/scan_flow.py and the live-polish run log). All run logs written to the gitignored `research/captures/` dir. No MACs or secret auth values in any committed file.

---

## Goals and results

| # | Goal | Status | Evidence |
|---|------|--------|----------|
| 1 | Confirm sensor in range (`research/scan_flow.py`) | **PASS** | Found `FLOW-00:43:A6` advertising service `30390100-4e55-4c10-9dce-b654f35fdf99` (Flow custom-service base), RSSI −68. (MAC only in gitignored run logs, never committed.) |
| 2 | Re-parse the btsnoop capture with L2CAP fragment reassembly; recover full 8-byte per-session AUTH values; store only in gitignored captures dir | **CONCLUDED: genuinely incomplete** | `research/reassemble_auth.py` reassembled both AUTH Write Req PDUs (session 1 record #01903, session 2 #02742, both ACL 0x0042). Each L2CAP length field = 11: a SINGLE unfragmented frame holding opcode(1)+handle(2)+8-byte value. But the btsnoop recorder truncated each AUTH record by exactly 4 bytes (HCI data-length 15, only 11 L2CAP bytes captured), and **no continuation fragment carrying the missing bytes exists** on connection 0x0042. Recovered 4/8 bytes per session only. Full per-session auth NOT recoverable from this capture. Log (gitignored): `research/captures/auth_reassembly.log`. |
| 3a | Experiment A — LIVE: connect, static AUTH_KEY, subscribe to every notifiable/indicatable char, ACTIVATE 0x02 every 5s for 60s; treat any 7-byte `01 02 00 XX XX 00 00` on ANY channel as live | **PASS — R2 solved** | Connected (this Windows PC); static AUTH_KEY accepted; subscribed to 9 notifiable/indicatable characteristics (handle 11 access-denied, skipped). **12 live readings**, all on COMMAND indication channel handle 36: `01 02 00 00 b1 00 00` (45.312 µg/m³) then `01 02 00 c0 b1 00 00` (45.504 µg/m³). Old R2 code only counted DATA notifications, so it missed these. Fixture: `tests/fixtures/live_overnight_20261109_172036Z.hex` (12 notifications, 12 command writes, NO MAC). Run log (gitignored): `research/captures/overnight_live_20261109_172036Z.log`. |
| 3b | Experiment B — HISTORY: connect, auth, subscribe all, bare `0x06` to COMMAND, capture 60s | **history silent** | Static AUTH_KEY accepted and `0x06` FETCH_HISTORY written, but over 60s only ONE notification: `01 06 02` on handle 36 (COMMAND ack to the `0x06` write) — **no history DATA records** on handle 39. Full per-session-1 auth unrecoverable (goal 2), so history likely needs it. Saved fixture contains only the command ack, not real history. Run log (gitignored): `research/captures/overnight_history_20261109_172512Z.log`. |
| 3c | PLATFORM CHECK — which machine ran the Nov 5 overnight probes: this PC or the Linux optiplex? | **CONCLUDED: Linux optiplex** | `docs/research/gatt-dump.md`, `live-stream.md`, `history-download.md` all state the Nov 5 probes used a "Linux Bluetooth adapter + bleak". This Windows PC's first successful connection was 16:10 on 2026-11-09 (live-polish log). Could **not** run a poll probe on the optiplex: `bleak` is NOT installed there (`import bleak` → ModuleNotFoundError), and the Flow is physically near this Windows PC. SSH reachable (`ssh Optiplex` → 192.168.86.4, key-based) but no BLE stack to probe with. |

---

## CASCADE (per overnight plan)

Live fixture arrived; history stayed silent → **finish the live parser side of C3, leave history for tomorrow.**

- **C3 live side: DONE.** `decode_live_pm_value` already handles the 7-byte `01 02 00 XX XX 00 00` pattern; a regression test (`tests/test_replay.py`) locks it in against the recorded hardware fixture (12 readings, band 45.0–46.0 µg/m³).
- **C3 history side + R4 (record layout): blocked, left for tomorrow.** Need history to flow and the full per-session auth before the record layout can be reversed and parsed.

---

## Conclusion

1. **Live streaming works on this Windows PC** via the ACTIVATE keep-alive; readings arrive on the **COMMAND indication channel** (not DATA). R2 is solved.
2. **The per-session AUTH value is NOT recoverable from the existing btsnoop capture** (each record truncated by 4 bytes; no reassembly fragments). History does not flow with static AUTH_KEY on this device.
3. **The Nov 5 overnight probes ran on the Linux optiplex**, not this PC.

---

## James — morning to-do (plain English)

1. **Get the full 8-byte per-session AUTH value.** The existing capture only has 4 of 8 bytes per session. Options: start a fresh btsnoop/HCI capture *before* the phone app opens (so the AUTH write isn't truncated), or read the value from a live device connection. Without it, history download almost certainly can't authenticate.
2. **Figure out why history (`0x06` to COMMAND) produces no DATA records** on this device with static AUTH_KEY — almost certainly auth-related (needs the per-session key from #1).
3. **Once a history fixture exists, continue R4** (reverse the history record layout: fields, offsets, endianness, units, timestamps) **then the C3 history parser**.
4. **(Optional)** For a Linux vs Windows comparison, install `bleak` on the optiplex (`ssh Optiplex`, key-based, no password) and run a poll probe there — but the Flow is physically near this Windows PC, so the optiplex's Bluetooth adapter may not even see it.

---

## Files touched

- `research/reassemble_auth.py` (new): L2CAP fragment reassembly of the btsnoop capture.
- `research/captures/auth_reassembly.log` (gitignored): auth reassembly verdict + partial bytes.
- `research/live_experiment.py` (new): Experiment A.
- `research/history_experiment.py` (new): Experiment B.
- `research/captures/overnight_live_20261109_172036Z.log` (gitignored): Experiment A run log (contains device MAC — **not committed**).
- `research/captures/overnight_history_20261109_172512Z.log` (gitignored): Experiment B run log (contains device MAC — **not committed**).
- `research/captures/optiplex_probe.sh` (in gitignored captures dir): Experiment C probe script.
- `tests/fixtures/live_overnight_20261109_172036Z.hex`: Experiment A fixture (12 readings, NO MAC).
- `tests/test_replay.py`: added regression test for the overnight live fixture.
- `docs/handoffs/overnight-20261110.md`: this document.
- `docs/TASKS.md`: updated R2 and C3 notes.

---

## Verification (this session)

- `pytest`: **51 passed** (including the new overnight-live regression test).
- `ruff check src tests`: **all checks passed**.
- `mypy src/flow_bt`: **no issues**.

---

## Reviewer note

Reviewer: verify the auth-reassembly verdict (4/8 bytes per session, no continuation fragments) against `research/captures/auth_reassembly.log` and the frame indices in `docs/research/capture-analysis-2.md` (#01903, #02742). Verify the live fixture decodes to 12 live readings and contains no MAC. Confirm Experiment B's single notification (`01 06 02`) is a command ack, not history data. Confirm no MACs or full auth values appear in any committed file. No [Critical] blocker from this run; history remains blocked pending the full per-session auth.

