# Dead ends, negative results and corrected assumptions

Keep these observations to avoid repeating experiments. Negative results
apply only to the tested conditions; an omitted prerequisite makes an
experiment inconclusive, not a proof of impossibility. Original transcripts
are linked in [evidence.md](evidence.md), not active specifications.

| Attempt / hypothesis | Evidence and outcome | Disposition |
|---|---|---|
| R1/R2, subscribe DATA only, ACTIVATE or alternate 01/03 | Nov 5: accepted writes, battery read OK, zero DATA; Nov 9 later found live readings on COMMAND | Superseded: subscribe both; never equate write acceptance or DATA silence with absence of live data |
| R3, static old time value + 01 05 00 | 90 s, zero DATA; repeated fetch with DATA+COMMAND (15 s), all subscriptions + 03 (15 s) also silent | Superseded by R13 fresh time + preamble |
| R2 overnight, polling 01 05 00 as live trigger | Nov 5 attempts 0/1/1 notifications (15/20/25 s), subsequent polls silent; no expected 05 start indication | Not a reliable live trigger; COMMAND + ACTIVATE proven later |
| Static AUTH_KEY / write success = authentication | Old value decodes to 2025-11-12T14:20:21Z and consistent milliseconds; R1 accepted it; old CLI silent at R13 | Rejected as a fixed key; use current dual time fields |
| Per-connection challenge read | R6: mailbox unchanged across unpaired reconnects; Nov 9 app capture no direct AUTH read; earlier read/overwrite persisted | No evidence for challenge-response; do not add challenge exchange |
| Counter/epoch, calendar-day constant, random nonce, slow counter; forge first 2 bytes (R7/R12/R12b) | Splitting uint32 values caused apparent patterns; ~98 s lag absorbed by fitted epoch; high timestamp word changes every 65,536 s; 6–7 b5 02 = 693 not 757 | Retired; all complete documented vectors fit two time fields. R12b not executed and would create inconsistent fields |
| Cryptographic session credential / key rotation / APK derivation as blocker | Nov 12 reviews proposed these from incorrect split-field model; R13 generated ordinary time fields and got DATA | Retired as necessary explanation; firmware internals unknown |
| R6/R9 stale mailbox replay, bare 06, reordered subscriptions | 60 s, zero history, 01 06 02 acknowledgement (one counter undercounted ack) | Bare command incomplete; don't repeat as positive control |
| R7 automated phone harvest | 24 cycles, 12 successful mailbox reads, 12 error/timeouts; no proven history flow | Data retained in AUTH table; repeated harvest unnecessary for time model |
| R11 mailbox replay + 01 05 00 | A without keep-alive: 0 DATA/0 COMMAND; B with 02 every 5 s: 0 DATA/17 live indications. Earlier runs crashed on len(service collection) or were empty | Negative result only; missing 02/03 preamble and potential staleness confounded test |
| R12 fresh phone sync then replay | 0 DATA/17 live indications over 90 s; observed payload ~1070 s stale; preamble absent | Same confounding; fresh app replay is not necessary after R13 |
| R5 pairing/bonding as mandatory | WinRT pair() failed on this link, AUTH accessible unpaired; R13 successful without demonstrated pairing step | Do not make pairing mandatory; other adapters/firmware unknown |
| Two concurrent BLE connections to same Flow / 3-byte bulk records | Nov 5 connection 0x0040 (handles 0x001d/0x0020) not mapped to Flow; R3 premise check could not identify it. Later identified Flow on 0x0042; R13 single link worked | Reject assumption of required second connection; unidentified traffic is not Flow evidence |
| Nov 9 bare 06 fetch, missing CCCD / 02 / 03 / 01 05 00 writes | Recorder truncation, missing events; 06 first seen after DATA; AUTH missing four bytes | Absence in truncated capture not absence on wire. Complete Nov 10 R10 capture and R13 supersede sequence claims |
| Reassemble missing Nov 9 AUTH bytes | Both AUTH PDUs unfragmented per L2CAP length; four missing bytes absent, no continuation found | Cannot recover those bytes from that file |
| Mandatory wait for 05 readiness / exact remaining count | R13 V1 succeeded without 05; R10 1/91 byte-count matches and 0/91 notification-count matches | Status hint only, no mandatory wait or completion inference |
| History cursors as sequential offset / count; 01 05 00 retry as guaranteed pagination | 91 distinct nonmonotonic 06 parameters, no simple observed relation; retries not independently validated | Keep cursor origin/derivation open; no guessed 06 values |
| 20-byte float as real live frame; 7/20-byte size as history discriminator | 20-byte synthetic test only; R10 contains short valid fragments, including live-shaped ambiguity; dropping short packets lost 28 bytes | Reject size-based filtering during fetch |
| 178/28 decoded records prove layout; filter on value range or monotonic time | R10 emits ~1.12e25 at offset 8654, overlaps and backward timestamps; finite check insufficient | Keep raw bytes, validate against app export and multiple captures |
| Hardcoded Nov 2026 timestamp ceiling | C8 found it expired 2026-11-12T18:05:52Z; later records dropped | Dynamic production bounds, explicit fixed analysis bounds |
| Silence / final 9-byte record / successful write proves complete history or no deletion | No authoritative completion or retention semantics measured | Treat downloads as attempts; do not assert completeness or safe deletion |
| Old R13 CLI run with stale constant | No history; C7 subsequently updated package and reported 540 bytes/28 candidates | Superseded; do not re-run old CLI implementation |

## Not yet tested

R13 V2–V5 (omit AUTH, omit preamble, stale-consistent time, inconsistent
fields) were stopped after successful V1. They are **not negative results**.
If necessary, repeat with independently comparable pending history and
fresh connections. Do not deliberately write stale or inconsistent values
to a device without understanding side effects and obtaining permission.
