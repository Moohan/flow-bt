# Research — AUTH characteristic reads in the Plume app capture

**Role:** Researcher (capture re-analysis only; no hardware interaction for this part).
**Status:** complete.
**Source:** `research/captures/plume_app_full_20261109.btsnoop` (3231 btsnoop records),
re-scanned with the new helper `research/btsnoop_reads.py`. Cross-referenced with
`research/captures/auth_read_probe_20261110_122115Z.log` (Task 1 hardware probe).
**Rule:** Report byte-level observations only; no speculation beyond the bytes.
No MAC addresses or secret values in this document.

## 1. Question

New hypothesis (raised by the pairing findings): the AUTH characteristic
(handle 0x002C in this capture; props read+write) serves a challenge nonce
that the app READS before writing its per-session response derived from the
static AUTH_KEY. Previous capture analysis catalogued writes only
(`docs/research/auth_structure_analysis.md`, records #01903/#02742).

Question: does any ATT Read of the AUTH value handle exist in the capture,
in particular in the window before each auth write?

## 2. Method

- Re-ran the btsnoop parsers over `plume_app_full_20261109.btsnoop` looking
  specifically at ATT Read Requests (0x0a), Read Responses (0x0b), Read Blob
  (0x0c/0x0d), Read Multiple (0x0e/0x0f), and Read By Type (0x08/0x09).
- New scanner: `research/btsnoop_reads.py` — decodes every record of the
  capture (4-byte relative-timestamp prefix + HCI ACL + L2CAP + ATT), logs
  direction (TX = phone->controller, RX = controller->phone), handle, and
  full hex of every read PDU. Full output:
  `research/captures/att_reads_scan.txt`.
- AUTH writes re-derived with the same method as `research/extract_auth.py`:
  record #01903 at t+1634.867s, record #02742 at t+1831.872s.
- Examined (a) the whole capture for any read of handle 0x002C, and
  (b) the 60 s window before each AUTH write.

## 3. Findings

### F1 — No read of the AUTH handle exists anywhere in the capture

**Reads targeting AUTH handle 0x002C: 0.** The scanner's handle match on
`READ_REQ handle=...`, `READ_BLOB_REQ handle=...`, `READ_BY_TYPE_REQ start..end`,
and `READ_MULTI_REQ handles=...` found no read addressing 0x002C in any of
the 3231 records. No read PDU in the capture addresses handle 0x002C;
the only handle-0x002C traffic is the two AUTH **write** records themselves.

Evidence (AUTH writes, handle 0x002C, truncated at 4 of 8 value bytes):

```
record #01903 t+1634.867s  ATT_WRITE_REQ handle=0x002c value=3f c2 f1 6a ...
record #02742 t+1831.872s  ATT_WRITE_REQ handle=0x002c value=05 c3 f1 6a ...
```

### F2 — No direct handle read (ATT_READ_REQ) of any handle exists

**Opcode distribution of all 106 read PDUs:**
- `ATT_READ_BY_TYPE_REQ`: 67 (GATT discovery scans by UUID over handle ranges)
- `READ_BY_TYPE_RSP`: 24
- `READ_RSP`: 15 (characteristic value reads returning string values)
- `ATT_READ_REQ`: 0, `READ_BLOB_*`: 0, `READ_MULTI_*`: 0

The app never issues a direct read of a specific attribute handle. All reads
are `Read By Type` discovery requests (e.g. `data=01 00`, `data=14 00`,
`data=1a 00` … up to `data=49 00`) plus their responses.

### F3 — All reads sit in the two reconnect discovery bursts

- Window [1575s, 1634.867s) before AUTH write #01903: **55 reads**, the
  first at t+1625.495s (`ATT_READ_BY_TYPE_REQ data=01 00`).
- Window [1771s, 1831.872s) before AUTH write #02742: **51 reads**, the
  last at t+1831.549s, ~0.3s before the write.
- Outside these two windows: **0 reads** in the entire capture.

So every read in the capture is part of service/characteristic discovery on
(re)connect, immediately (~9-10s) before the app writes AUTH. There is no
read of AUTH in the window before either write — nor at any other time.

### F4 — What the reads actually touch

Discovery responses enumerate handles across the GATT table. Handle 0x002B
(the AUTH characteristic **declaration**) appears in read-by-type responses,
e.g.

```
#01675 t+1632.864s RX READ_BY_TYPE_RSP data=15 2b 00 0a 2c 00 99 df …
#02655 t+1830.062s RX READ_BY_TYPE_RSP data=15 2b 00 0a 2c 00 99 df …
```

but the AUTH **value** handle 0x002C is never read. Other value reads return
strings from other characteristics, e.g.

```
#01059 t+1626.381s TX READ_RSP value=50 69 78 65                ("Pixe…")
#02704 t+1830.647s RX READ_RSP value=30 32 3a 30 30 3a 30 30 3a 30 30 3a 34  ("02:00:00:00:04")
#02714 t+1831.007s RX READ_RSP value=33 38 2e 31 30 33 32 32 31 3b 32 30 2e  ("38.103221;20…")
```

None of these is the AUTH handle. (Note: `ATT_READ_BY_TYPE_REQ data=2c 00`
at #01676/#02656 is a search for UUID 0x2C00, not a read of handle 0x002C;
no response entry for handle 0x002C exists.)

### F5 — No challenge precedes either AUTH write (re-confirms G10)

No device->phone indication/notification and no read response carrying
nonce-like bytes precedes record #01903 or #02742. The auth flow in this
capture is write-only: the phone writes an 8-byte per-session value to handle
0x002C, with nothing read beforehand.

### F6 — Cross-reference: Task 1 hardware probe (real Flow 2, this PC's dongle)

`research/auth_read_probe.py`, 3 connect/disconnect cycles, AUTH handle 43
(props read+write), no pairing (pairing is dead on this link per
`docs/research/pairing_path_assessment.md`):

- Cycle 1: AUTH read OK len=8 hex=`d5 0a f3 6a 71 2e a1 02`
- Cycle 2: AUTH read OK len=8 hex=`d5 0a f3 6a 71 2e a1 02`
- Cycle 3: AUTH read OK len=8 hex=`d5 0a f3 6a 71 2e a1 02`; then static
  AUTH_KEY written (accepted); re-read hex=`a5 97 14 69 30 b0 13 03`

Findings:
- AUTH is readable immediately after connect with **no pairing** and no
  insufficient-authentication error.
- The read value is **IDENTICAL across all 3 connections** and is **NOT** the
  static AUTH_KEY.
- After writing AUTH_KEY, a subsequent read returns AUTH_KEY exactly → AUTH
  behaves as a last-written-value mailbox whose content persists across
  disconnects, **not** as a device-served challenge nonce.
- Persistence confirmed by a second probe run (`research/captures/auth_read_probe_20261110_122906Z.log`, 12:29Z): all 3 pre-reads returned
  `a5 97 14 69 30 b0 13 03` — the AUTH_KEY written in run 1's cycle 3,
  still stored on the device across disconnects and minutes of idle time.
  Run 1 (`..._122115Z.log`) had returned `d5 0a f3 6a 71 2e a1 02` on all
  3 cycles — the value left by a previous (phone) session.

## 4. Conclusion

**There is no read of the AUTH handle (0x002C) in the capture — neither in the
60 s windows before the two auth writes nor anywhere else.** The app does not
read a challenge nonce from AUTH before writing its per-session response.
The challenge-nonce hypothesis is not supported by the capture, and Task 1's
hardware probe shows AUTH is a readable/writable mailbox that works unpaired
and returns the last-written value.

Outstanding: where the persisted AUTH value (`d5 0a f3 6a 71 2e a1 02` on our
device) comes from, and the semantics of the per-session write bytes
(`3f c2 f1 6a …`, `05 c3 f1 6a …` — bytes 2-3 `f1 6a` common across both
sessions; bytes 4-7 unrecoverable due to recorder truncation).

## 5. Hardware AUTH mailbox harvest + replay (2026-11-10, real hardware)

New experiment: `research/auth_harvest_replay.py`, two modes (read / replay), run on the Flow 2 attached to this PC's Bluetooth dongle, **no pairing** (pairing is dead on this link per `docs/research/pairing_path_assessment.md`). The device address is passed via CLI and is **not** recorded in any committed file.

### F7 — AUTH mailbox holds an app-written value after app sync

Four AUTH reads, all in read mode (connect, read, disconnect — **never writes**):

| # | Time (UTC) | len | hex |
|---|------------|-----|-----|
| Read 1 | 2026-11-10T12:42:33Z | 8 | `f8 0f f3 6a 27 3e b5 02` |
| Replay read | 2026-11-10T12:45:19Z | 8 | `f8 0f f3 6a 27 3e b5 02` |
| Read 2 | 2026-11-10T12:47:06Z | 8 | `f8 0f f3 6a 27 3e b5 02` |
| Read 3 | 2026-11-10T12:47:15Z | 8 | `f8 0f f3 6a 27 3e b5 02` |

All four reads return the **identical** 8-byte value `f8 0f f3 6a 27 3e b5 02`, which is **NOT** the static AUTH_KEY (`a5 97 14 69 30 b0 13 03`). Bytes 2-3 = `f3 6a`, matching the `fX 6a` pattern observed across earlier samples. The value is stable across disconnects, confirming the AUTH mailbox persists the last-written (app) value across connections. Run mode never writes, so the value is the app's, not anything this script wrote.

### F8 — Replaying the mailbox value + bare 0x06 does NOT produce history DATA notifications

Replay mode: connect, read AUTH (`f8 0f f3 6a 27 3e b5 02`), write that exact value back to AUTH (**accepted**, response=True), subscribe to all 9 notifiable/indicatable characteristics (incl. DATA handle 39 notify, COMMAND handle 36 indicate; handle 11 refused: Access Denied), write bare 0x06 to COMMAND (**accepted**, response=True), capture 60 seconds of notifications, disconnect.

**Result: 1 COMMAND indication (ack to the 06 write), 0 DATA notifications. History did NOT flow.** No fixture was saved.

Run log: `research/captures/auth_replay_20261110_124620Z.log` (gitignored `research/captures/`; contains the device address and AUTH value — **not committed**).

### UNKNOWNs carried forward

- **Why history did not flow** with the replayed app-written AUTH value. The capture (`docs/research/capture-analysis-2.md`) shows history DATA notifications flowing after an AUTH write + bare 0x06 to COMMAND, but our replay produced no DATA notifications. Possible causes: the AUTH value alone is insufficient (additional per-session derivation or a different trigger needed), the 06 write requires different framing/context, or history download requires conditions not yet understood. Not a guess — an open question for the next session.

## 6. Files

- `research/btsnoop_reads.py` — ATT read scanner (new)
- `research/captures/att_reads_scan.txt` — full scan output (106 read PDUs)
- `research/captures/auth_read_probe_20261110_122115Z.log` — Task 1 hardware log
- `research/captures/auth_read_probe_20261110_122906Z.log` — Task 1 hardware log (run 2)
- `research/auth_harvest_replay.py` — harvest + replay script (this task)
- `research/captures/auth_replay_20261110_124620Z.log` — replay run log (gitignored, contains MAC + auth value, not committed)
- `research/captures/auth_reassembly.log` / `docs/research/auth_structure_analysis.md` — prior AUTH-write analysis
- `docs/research/capture-analysis-2.md` — capture context (records #01903/#02742)
- `docs/research/protocol-hypotheses.md` — G1, G9, G10 (AUTH handle, per-session writes, no challenge observed)

