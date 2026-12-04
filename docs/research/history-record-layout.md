# History records: candidate decoder, not a verified wire format

## Candidate layout

`[type:1][timestamp:4 LE][value:4 LE float32][extra:N]` (minimum 9 bytes).
Observed candidate type codes: 00, 01, 02, 03, 04, 06, 07, 08, 0d.
The small repeating set and shared timestamps suggest reading kinds; **all
history channel mappings and units remain unknown**. Do not infer channel
identity from plausible magnitudes alone.

From the Nov 9 fixture, the first header is
`03 ef ba f1 6a 00 00 00 40`, followed by `03 03 00 00`.
At timestamp 0x6af1bbde candidate types include 08 (100), 01 (~5.2908),
02 (224), 07 (12355) and 0d (1). The dominant early gap between plausible
starts was 13 bytes, with other lengths including 9, 15, 37 and 49.
The extra bytes may be flags, another field, padding, or material lost
to incorrect framing. The final 9-byte candidate
`02 23 c3 f1 6a 00 00 57 43` decodes as 215; no evidence makes it
an end marker. Session timestamps overlap, so do not assume a clean
non-overlapping incremental export.

The package scans all plausible type/timestamp starts, choosing the next
candidate as the boundary; it discards the earlier of overlapping headers,
ignores bytes before the first, and retains trailing bytes as extra. This
is a reproducible heuristic, not ground truth. Timestamp bounds default
to 1600000000 (September 2020) and now +48 h; tests/analysis may supply
fixed bounds. Never reintroduce an expiring hardcoded production bound.

## Reproduce

From the repository root, after installing the development dependencies:

```sh
python -m research.audit_history
```

The audit independently counts candidate starts using the same timestamp/type
plausibility heuristic, then calls the production parser for parsed counts,
values and timestamp ordering. It is not an independent decoder. It runs with a fixed upper bound of 2026-12-06T00:00:00Z, rather than the
machine clock. It counts adjacent candidate starts separated by fewer than
nine bytes; those starts cannot both be valid non-overlapping headers.
A magnitude above 1e6 is an investigation flag, not a channel validity rule.

## Offline audit (4 December 2026)

| Fixture | Notifications | Raw bytes | Candidates | Overlapping candidates | Parsed records | Magnitude > 1e6 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| R10 | 265 | 43,912 | 2,378 | 124 | 2,254 | 1 |
| R13 | 3 | 540 | 28 | 0 | 28 | 0 |
| App capture Nov 9 | 29 | 3,488 | 184 | 6 | 178 | 0 |

**High confidence (fixture observations):** the declared byte counts matched every notification in these fixtures. R10
contains 13- and 15-byte notifications which the old transport omitted.
Examples (payload bytes):

- 13 bytes: `0d df 81 f3 6a 00 00 80 3f 03 03 00 00`
- 15 bytes: `06 12 82 f3 6a cd cc 34 42 05 02 00 02 01 00`

At R10 offset 8654 the nine-byte candidate header is `02 39 99 14 69 00 99 14 69`.
**High confidence (decoder output), low confidence (record interpretation):**
The R10 parser emits a type 0x02 float of approximately 1.12277e25 at byte
offset 8654 (timestamp 1762957625); this is not a credible air-quality
measurement. All three parsed outputs are finite, so a finite-value check
alone is insufficient. Candidate records occasionally move backwards in
time (R10: 156, R13: 1, Nov 9 app capture: 14); strict chronological ordering
would therefore be an unvalidated assumption.

Do not interpret the candidate or parsed counts as ground truth. The parser
chooses boundaries using the next plausible type/timestamp, including inside
payloads. If two starts overlap it silently skips the earlier one. The
28-record R13 count is a useful regression target, not proof of correct
framing on other captures.

## UNKNOWNs

- True record boundaries, channel mappings, units and validity ranges.
- Whether backward timestamps reflect valid records or false starts.
- Whether live DATA is interleaved with history, and how to distinguish it.
- How opaque pagination cursors and end-of-history signals work.

## Proposed next investigations

- Preserve capture order and characteristic identity, and distinguish
  notification boundaries from record boundaries.
- Build a byte-accounting decoder which records rejected/ambiguous spans
  and offsets; retain the original raw stream for reanalysis.
- Compare competing layouts against several independent captures and the
  official export rather than tuning to a single fixture. Use explicit
  per-capture timestamp bounds and test all hypothesised channel mappings.
- Establish evidence for cursor generation and completion before claiming
  complete history. Repeated 01 05 00 is a retry, not proven pagination.
- Distinguish a clean silence timeout from disconnect, hard deadline and no
  data. Never infer completeness merely because a request terminated.
- If later local Cline notes or APK/Ghidra findings become available, compare them against the evidence.
  Preserve AUTH and the verified R13 command sequence in the meantime.

These are research priorities, not assertions of a solved wire protocol.

