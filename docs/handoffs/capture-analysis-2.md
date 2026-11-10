# Handoff — Capture analysis 2: full analysis of `plume_app_full_20261109.btsnoop`

## What was done
Analyzed `research/captures/plume_app_full_20261109.btsnoop` (142 KB, ~3231 btsnoop records, two full app sessions) with a pure-Python btsnoop parser (tshark/Wireshark not available in this headless environment). No live hardware interaction. All claims trace to record indices (#NNNNN) and capture-relative timestamps.

## Key findings (full detail: docs/research/capture-analysis-2.md)
1. **Connections:** handle 0x0042 = the Flow (random addr = `<device_address>`). Two sessions on this SINGLE connection: S1 connect #01480 t=1631.634s → disconnect t=1709.550s; S2 connect #02558 t=1829.142s → disconnect t=1924.163s. Handle 0x0041 = unrelated public device (#00970 t=1625.321s) — confirms the OLD capture's second connection was also unrelated.
2. **Direction:** btsnoop `packet_flags` has no clean direction bit; direction derived from HCI type + ATT opcode semantics (0x12 Write Req = phone→device). Old parser's direction assumption was wrong.
3. **AUTH mystery (highest):** static AUTH_KEY absent from capture (count=0). One 8-byte AUTH write per session to AUTH value handle 0x002C: S1 #01903 t=1634.867s `[AUTH_RESP_S1]`, S2 #02742 t=1831.872s `[AUTH_RESP_S2]` — remaining bytes truncated in capture (L2CAP length says 11-byte ATT payload). Values differ per session → per-session key, not static/per-device; challenge-response unproven.
4. **History:** trigger = phone `0x06` write to COMMAND 0x0025 (16× across sessions), replacing `01 05 00` (which yielded zero notifications). Cycle: `06` write → COMMAND indications (`01 02 00`/`05`) → DATA notifications (0x0028) with chunked records. S1: 22 notifications / 9134 bytes. S2: 7 notifications / 1301 bytes (incremental quick sync, timestamps overlap S1's range).
5. **Termination/deletion:** both sessions end: last data → `06` probe (no more data) → command indications → ~4s silence → disconnect (evt 0x05 payload truncated, reason unknown). Session 2 retrieves data (retain, not offload-and-delete), does NOT re-fetch full S1 history. **No delete or ack-like write observed anywhere.** FORBIDDEN rule STAYS.
6. **Spec:** updated known-good sequence for `research/history_download.py` (connect → discover by UUID → per-session 8-byte AUTH to 0x002C → subscribe DATA+COMMAND CCCDs → `0x06` FETCH_HISTORY → collect DATA notifications → timeout/silence termination → no delete/ack). HUMAN ACTION NEEDED blocks for AUTH challenge/derivation, end marker, deletion semantics, record layout (R4/C3).

## Files touched
- Created: `docs/research/capture-analysis-2.md` (this analysis), `docs/handoffs/capture-analysis-2.md` (this handoff).
- Created (research scripts, not fixtures): `research/btsnoop_full.py`, `research/timeline_0042.py`, `research/history_compare.py`, `research/writes_list.py`, `research/raw_dump.py`, `research/scan_events.py`.
- Scratch decodes (not committed): `research/captures/*.txt`.
- No changes to `src/`, `tests/`, or committed fixtures. No MACs or secret values committed.

## Open questions / suggested next tasks
- R3 (history capture) is now unblocked at the protocol level: history flows on a SINGLE connection (0x0042) via `0x06` to COMMAND. The old R3 assumption (second concurrent connection / `01 05 00`) is invalidated by this capture. PM to decide whether to retarget R3/R4 accordingly.
- Coder spec available in capture-analysis-2.md §7 for C2/C3 work (replay backend already done in C1).
- HUMAN ACTION NEEDED items (capture-analysis-2.md §7.4): AUTH challenge/derivation, end-of-download marker, deletion semantics, history record layout (R4/C3).

## Reviewer note
Reviewer should verify each verdict against the capture (frame numbers cited) before the task is marked done. No [Critical] blocker identified in this analysis; AUTH challenge-response and deletion semantics are explicitly labeled unproven.
