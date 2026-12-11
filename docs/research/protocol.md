# Flow 2 BLE protocol: current evidence and limits

Start here. This is the canonical protocol reference, consolidated on
4 December 2026. It distinguishes measured captures, demonstrated hardware
behaviour, and implementation heuristics. No new hardware testing was
performed during the consolidation.

## GATT

Use UUIDs, never capture-local ATT handles. Custom service base
`30390000-4E55-4C10-9DCE-B654F35FDF99`.

| Characteristic | UUID prefix | R10 value handle | R13 value handle | Properties |
|---|---|---|---|---|
| COMMAND | 30390101 | 0x0025 | 0x0024 | write, indicate |
| DATA | 30390102 | 0x0028 | 0x0027 | notify |
| AUTH (time sync) | 30390201 | 0x002c | 0x002b | read, write |
| Battery | standard 0x2a19 | discover | discover | read |

R1 recorded ten services, including extra custom services 30390300,
30390400 and 30390500; purpose unknown. Full original discovery is in
[`tests/fixtures/gatt_table.hex`](../../tests/fixtures/gatt_table.hex).
R13 negotiated MTU 247; R10 observed 247/517 negotiation. MTU varies and
notification boundaries are not record boundaries.

## Demonstrated history initialisation (R13, C7)

1. Ensure the device is awake and the app has released its connection.
2. Connect and discover by UUID. Subscribe to DATA notifications and COMMAND
   indications before command writes; CCCD values 01 00 and 02 00 respectively
   were observed in R10. Bleak handles ATT confirmation.
3. Write the fresh [eight-byte time payload](auth-value-structure.md) to AUTH
   with response. R13 vector: `bd 9c f5 6a 48 66 5e 02`.
4. Write COMMAND `02`, then `03`, with response. A `05` indication was
   **not** received in R13 despite a 15 s wait; do not require one.
5. Write COMMAND `01 05 00` with response; collect every DATA fragment in
   arrival order. R13 V1 yielded 244 + 244 + 52 = 540 bytes in 60 s, with
   three COMMAND indications. C7 reported a successful CLI run with the
   same counts after switching to time payload. This establishes a working
   sequence, not the necessity of each step or completeness of the download.

Before subscribing, COMMAND writes with response produced ATT 0xFD (CCCD
improperly configured) in earlier hardware work. R13 reported a partial
Windows cached GATT table; a fresh service discovery was needed on that
machine. Neither issue proves that pairing is required.

## COMMAND grammar and history flow

| Value | Evidence and interpretation |
|---|---|
| 02 | ACTIVATE; recurring ~5 s keep-alive produced live COMMAND readings |
| 03 | status/preamble; a 05 indication followed it in R10 |
| 01 05 00 | demonstrated history trigger; first R10 DATA ~0.09 s later |
| 06 + four bytes | 91 distinct, non-monotonic parameters in R10; associated with subsequent pages; derivation/origin unknown |
| 01 06 00 / 01 06 02 | observed COMMAND responses; not proof of successful history download |
| 05 + LE uint32 | status hint, exact semantics unknown |

The committed R10 fixture contains 275 COMMAND writes: 92 ACTIVATE, one
03, 91 fetch, 91 five-byte pagination writes. Earlier 93-ACTIVATE count
incorrectly included the 03. The 91 parameters are distinct and do not
behave like simple offsets or counts. Do not infer cryptography, that they
are device-issued, or that synthesis is impossible merely from this.
The app interleaves 06, 02 and 01 05 00; replaying only 01 05 00 is a
best-effort stall retry, **not validated pagination**. Bare 06 was never
observed as a complete app write; earlier captures lost its parameters.

In the R10 raw-capture report, 91 status indications ranged 13–717 and
were non-monotonic: only 1/91 matched remaining byte count, 0/91 matched
notification count. Final 05 0f 00 00 00 preceded a 15-byte DATA notification
by ~0.397 s. This coincidence does not establish an end marker.
The package exposes silence, deadline and disconnection as distinct
termination reasons; none proves complete history. No verified deletion
command or retention guarantee: do not send guessed writes, and capture
a baseline before experimenting.

## Live readings

Real hardware produced `01 02 00 XX XX 00 00`, with the working PM2.5
interpretation uint16 LE at offset 3 / 1000 µg/m³. Examples:
`01 02 00 80 3a 00 00` → 14.976;
`01 02 00 c0 84 00 00` → 33.984.
Nov 9 overnight run: 12 readings on COMMAND while activating every 5 s;
values ~45.3–45.5. Earlier Nov 5 reports observed live-shaped DATA after
polling but channel identity should be retained in future captures.
The 20-byte float format is synthetic/legacy, not demonstrated hardware.
No verified DATA discriminator exists during history fetches; preserve
all fragments rather than throw away live-shaped or short packets.

## Further reading

- [AUTH evidence](auth-value-structure.md)
- [History framing and reproducible audit](history-record-layout.md)
- [Failed experiments and corrections](dead-ends.md)
- [Capture provenance, historical source index and research tools](evidence.md)
- [Active research priorities](../TASKS.md)
