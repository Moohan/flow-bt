# Research — COMMAND handle write inventory (Task 2)

**Role:** Researcher (capture re-analysis only; no hardware interaction for this part).
**Status:** complete.
**Source:**
- `research/captures/plume_app_full_20261109.btsnoop` (Nov 9 app session; 3231 btsnoop records; gitignored; parsed with `research/btsnoop_writes.py` / `research/btsnoop_condensed.py`).
- `research/captures/plume_app_sync_20261105.pcapng` (Nov 5 app sync; 1747 Enhanced Packet Blocks; parsed with `research/pcapng_inventory.py` / `research/pcapng_command_inventory.py`).
- Context: `docs/research/app-session-sequence.md` (Nov 9 btsnoop session reconstruction).

**Rule:** Report byte-level observations only; no speculation beyond the bytes. No MAC addresses or secret values in committed files. Handle numbers are capture-local.

## 1. Question

Enumerate EVERY ATT write to the COMMAND characteristic handle in both captures (complete and truncated), with visible bytes, timestamp, and what device->phone traffic followed within 2 seconds (DATA notification, indication, or nothing). Key questions:
- Are DATA chunks preceded by truncated multi-byte writes (parameterised commands we cannot yet read)?
- Is the bare `0x06` possibly an acknowledgement rather than the fetch command?
- Does the Nov 5 pcapng contain COMPLETE write records without truncation, and if so what are the full command values?

## 2. Handle mapping (capture-local)

| capture | COMMAND handle | DATA handle | AUTH handle | notes |
|---|---|---|---|---|
| Nov 9 btsnoop | 0x0025 | 0x0028 | 0x002c | per `docs/research/app-session-sequence.md` |
| Nov 5 pcapng | 0x0025 | 0x0028 | — | same values in this capture |

COMMAND = 0x0025 in both captures. DATA notifications flow on handle 0x0028. Production code must discover characteristics by UUID, never hardcode handles.

## 3. Nov 5 pcapng — complete command inventory

`plume_app_sync_20261105.pcapng`: 1747 packets, connection 0x0042. Every phone->device write to COMMAND 0x0025 is an ATT WRITE_REQ. 95 writes total:

| value | count | truncated? | what follows within 2 s |
|---|---:|---|---|
| `02` (ACTIVATE keep-alive) | 32 | No (complete) | WRITE_RSP, then COMMAND indication `01 02 00` (live reading) |
| `01 05 00` (FETCH_HISTORY, old form) | 31 | No (complete) | WRITE_RSP, then DATA notifications on 0x0028 |
| `06 <params>` | 31 | **Yes (all truncated)** | WRITE_RSP, then COMMAND indication `01 06 00` (ack); **no DATA** |
| `03` | 1 | No | (not followed by DATA within 2 s) |

### F1 — Nov 5 contains COMPLETE write records (full values extractable)

The `02` and `01 05 00` writes are NOT truncated. Full values:
- ACTIVATE = `02` (1 byte)
- `01 05 00` = 3 bytes

Every `01 05 00` write is followed within ~40 ms by a WRITE_RSP and then DATA notifications on handle 0x0028 (e.g. `02 65 8b`, `3e 00 80`, `02 06 00`, …). So in this capture, `01 05 00` is the command that precedes history DATA chunks.

### F2 — The `06` write is NEVER bare; it is always a TRUNCATED multi-byte parameterised command

All 31 `06` writes are truncated (L2CAP datalen 12, only the leading `06` plus 1–2 parameter bytes visible before recorder cut-off), e.g. visible prefixes:
`06 e0 90`, `06 2f 9b`, `06 ef fb`, `06 44 b9`, `06 e2 75`, `06 a9 ee`, `06 9b 5a`.

The full `06` value is NOT recoverable from the capture (trailing bytes dropped by the recorder). Each `06` write is followed within ~30 ms by a WRITE_RSP (write accepted) and then a COMMAND indication `01 06 00` on handle 0x0025. **No DATA notification follows a `06` write within 2 s.**

### F3 — DATA chunks are preceded by complete `01 05 00`, NOT by truncated `06` writes

Every DATA notification burst on handle 0x0028 is preceded (tens of ms earlier) by a complete `01 05 00` WRITE_REQ to COMMAND 0x0025, not by a `06` write. The `06` command is followed only by an ack (`01 06 00`).

### F4 — Is bare `0x06` an acknowledgement rather than the fetch command?

A clean bare `0x06` is never observed on the wire in either capture — every `06` is a truncated multi-byte command (`06` + parameters). In the Nov 5 pcapng, `06` is followed by an ack (`01 06 00`) and no DATA, while `01 05 00` is followed by DATA. This supports the hypothesis that `0x06` behaves more like an acknowledgement/completion command than the history fetch trigger — but because the `06` command's parameter bytes are unrecoverable (truncated), this cannot be confirmed or ruled out. UNKNOWN.

## 4. Nov 9 btsnoop — COMMAND write inventory

`plume_app_full_20261109.btsnoop`: 3231 records, two app sessions on ACL 0x0042. Writes to COMMAND 0x0025:

| count | value | truncated? | visible bytes |
|---:|---|---|---|
| 16 | `06` | **Yes (all)** | only `06` seen (L2CAP plen 12, captured 8 → full value 5 bytes, 4 missing) |

Every `06` write is an ATT WRITE_REQ (response=True); no WRITE_CMD. All are truncated: the recorder dropped the trailing 4 value bytes, so the full `06` command is unrecoverable (same truncation class as the AUTH writes to 0x002c, which lost 4 of 8 bytes each).

### F5 — In Nov 9, `06` IS followed by DATA (history flows)

For each `06` write to COMMAND 0x0025, within ~0.2–1.1 s the device sends a COMMAND indication on 0x0025 (`01 02 00` or `05`), and for 7 of the 16 writes DATA notifications on handle 0x0028 also follow within 2 s (e.g. after write #01969 at t+1635.706 s: DATA chunk at t+0.353 s, then a sustained stream of DATA notifications).

So in the Nov 9 capture, the `06` write to COMMAND IS associated with history DATA flowing — consistent with `docs/research/app-session-sequence.md`: per-session AUTH write → `0x06` FETCH_HISTORY → collect DATA → paginate with repeated `0x06`.

## 5. Cross-capture comparison (key contradiction)

| aspect | Nov 5 pcapng | Nov 9 btsnoop |
|---|---|---|
| `06` on wire | truncated multi-byte (`06 XX YY …`) | truncated multi-byte (`06` + 4 missing) |
| `06` followed by DATA within 2 s? | **No** — followed by ack `01 06 00` only | **Yes** (7/16 writes) — DATA follows |
| What precedes DATA? | complete `01 05 00` | `06` (after per-session AUTH write) |
| Complete (non-truncated) writes? | Yes: `01 05 00`, `02` | No — all writes truncated by recorder |

The two captures disagree on whether `06` triggers DATA. Since the `06` command's parameter bytes are unrecoverable in both captures, the two `06` commands may be DIFFERENT commands (different hidden parameters). `0x06` alone is not a well-defined command on the wire — it is always parameterised and truncated.

## 6. Summary of what is measured vs unknown

**Measured:**
- COMMAND handle = 0x0025 in both captures; DATA = 0x0028.
- All phone->device COMMAND writes are ATT WRITE_REQ (response=True); no WRITE_CMD for AUTH/FETCH_HISTORY.
- Nov 5: complete extractable commands `01 05 00` (→ DATA) and `02` (ACTIVATE, → live).
- `06` is never bare: always a truncated multi-byte parameterised command in both captures.
- Nov 5: `06` → ack `01 06 00`, no DATA. Nov 9: `06` → DATA flows (after AUTH write).
- Recorder truncation hides the trailing bytes of every multi-byte command (Nov 5 `06`: 1–3 bytes visible of a 12-byte L2CAP payload; Nov 9 `06`: 1 byte visible of 5; AUTH writes: 4 of 8 bytes).

**Unknown:**
- The full `06` command value (parameters) in both captures — unrecoverable due to recorder truncation.
- Whether Nov 5 `06` and Nov 9 `06` are the same or different commands.
- Whether `0x06` is an acknowledgement, a fetch command with parameters, or both depending on parameters.
- Why `01 05 00` triggers DATA in Nov 5 but capture-analysis-2 (Nov 9 / PC experiments) associated history with `06`.

## 7. Files
- `research/pcapng_inventory.py`, `research/pcapng_command_inventory.py` — Nov 5 pcapng parsers
- `research/btsnoop_writes.py`, `research/btsnoop_condensed.py` — Nov 9 btsnoop parsers
- `research/captures/pcapng_inventory.txt`, `research/captures/pcapng_command_summary.txt` — Nov 5 dumps
- `research/captures/btsnoop_out2.txt`, `research/captures/btsnoop_condensed.txt` — Nov 9 dumps
- Captures (gitignored, never committed): `plume_app_sync_20261105.pcapng`, `plume_app_full_20261109.btsnoop`

## 8. Task 3 — hardware cross-check: reordered connect cycle

Ran `research/auth_replay_reordered.py` against real hardware (no phone sync; the sensor was connectable). Sequence: connect → subscribe DATA notify (handle 39) + COMMAND indicate (handle 36) CCCDs FIRST → read AUTH mailbox → write that exact value back to AUTH → write bare `0x06` to COMMAND → capture 60 s, logging every notification.

- AUTH mailbox read: `ba 26 f3 6a 3e 26 0e 03` (len 8) — matches cycle 24's value; the mailbox persists the last app-written value.
- AUTH write accepted; COMMAND write `06` accepted.
- 60 s capture: **Notifications=1, DATA=0, COMMAND_indications=0**. The single event was `01 06 02` (the FETCH_HISTORY ack).
- **History did NOT flow.** Run log: `research/captures/auth_replay_reordered_20261110_145205Z.log` (gitignored).

This matches the capture finding that `06` alone yields only an ack (`01 06 00` in Nov 5 / `01 06 02` here), and confirms that reordering the subscription before the auth write does not enable history download. The per-session AUTH derivation remains the missing piece.


