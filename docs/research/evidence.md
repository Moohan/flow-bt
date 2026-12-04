# Capture evidence and research provenance

## Evidence policy

Committed hex fixtures are the inspectable byte-level source; local raw
captures and log paths below are historical references, not files verified
accessible during consolidation. Never commit raw captures, MAC addresses
or unrelated device identifiers. Do not rewrite fixtures just to match a
hypothesis. The current hex fixture format cannot encode a complete mixed-channel
ATT timeline; retain full raw logs and derive DATA-only fixtures. Use a separate ignored output directory for re-extraction,
compare against committed fixtures, and review any diff.

| Capture / run | Source and scope | Inspectable evidence |
|---|---|---|
| R1 GATT dump | Nov 5 hardware, Linux | `tests/fixtures/gatt_table.hex` |
| R2/R3 negative probes | Nov 5 hardware; zero DATA despite writes | `live_20261105_*.hex`, `history_20261105_*.hex` |
| Nov 5 app pcapng | `research/captures/plume_app_sync_20261105.pcapng`; 1,747 EPBs; all 63 relevant DATA notifications truncated | `history_appcapture_20261105.hex` (empty, not absence of traffic) |
| Nov 9 app btsnoop | `research/captures/plume_app_full_20261109.btsnoop`; 3,231 records; two sessions; AUTH writes truncated by 4 bytes | `history_appcapture_20261109.hex`: 29 notifications, 3,488 retained bytes; earlier reports gave conflicting totals; use the committed retained bytes, not declared lengths |
| Nov 9 live experiment | COMMAND 12 indications, ~45.3–45.5 µg/m³ | `live_overnight_20261109_172036Z.hex` |
| Nov 9 bare 06 negative | COMMAND acknowledgement only | `history_overnight_20261109_172512Z.hex` |
| R10 Nov 10 bugreport | `r10_bugreport_20261110_2044Z.zip`, extracted `r10_btsnoop_hci_last_20261110_2044Z.log` and `r10_btsnoop_hci_20261110_2044Z.log`; reported 6,130+905 records | `history_r10_20261110_2044Z.hex`: 265 notifications, 43,912 bytes, full COMMAND writes |
| R13 Nov 12 positive control | `r13_V1_20261112_110157Z.log`, `r13_V1_fixture_20261112_110337Z.hex`; C7 CLI log and CSV local only | `history_r13_20261112_1103Z.hex`: 3 DATA, 540 bytes |
| Synthetic legacy live | generated, not real hardware | `synthetic_live.hex` |

All fixture paths are under [tests/fixtures](../../tests/fixtures/).
Nov 9 capture sessions: Flow ACL 0x0042 at relative 1631.634–1709.550 s
and 1829.142–1924.163 s. AUTH records #01903 and #02742; first DATA
1635.519 s; first visible truncated 06 after it at 1635.706 s. Recorder
uses 12-byte file header and 4-byte relative timestamp prefix; flags
unreliable, use ATT semantics for request/response direction. In R10,
the analysis skipped a torn initial record and parsed from offset 44;
packet HCI type starts directly at record payload. Do not mix these
format assumptions or equate a capture-local handle with device identity.
The Nov 5 pcapng has different framing and limited captured length.
The Nov 9 record lengths are inconsistent; the retained DATA bytes are
inspectable but should not be called proven complete wire PDUs just because
a heuristic record fits them.

## Historical sources (immutable, not current instructions)

The [pre-consolidation tree](https://github.com/Moohan/flow-bt/tree/935f6b864d91e06cfc05d1db621fa02a9db5783c) contains all original source files.
The following links preserve detailed logs, tables, old commands and
reasoning, including incorrect/superseded statements. Use only for
provenance, never as executable instructions.

- [Original research directory](https://github.com/Moohan/flow-bt/tree/935f6b864d91e06cfc05d1db621fa02a9db5783c/docs/research): 17 reports including GATT, app captures, AUTH read/time analysis, command inventory, framing and pairing.
- [Original handoffs](https://github.com/Moohan/flow-bt/tree/935f6b864d91e06cfc05d1db621fa02a9db5783c/docs/handoffs): R1–R13, C1–C9, capture analyses and overnight runs; R5 not completed as a standalone handoff.
- [Original dispatch prompts](https://github.com/Moohan/flow-bt/tree/935f6b864d91e06cfc05d1db621fa02a9db5783c/docs/dispatches): historical experiment plans, including unrun variants.
- [Original external-model reviews](https://github.com/Moohan/flow-bt/tree/935f6b864d91e06cfc05d1db621fa02a9db5783c/docs/reviews): speculative hypotheses and the time-field correction; not independent hardware measurements.
- [Original task board](https://github.com/Moohan/flow-bt/blob/935f6b864d91e06cfc05d1db621fa02a9db5783c/docs/TASKS.md): historical IDs, dates, commits and status notes.
- [Original scripts](https://github.com/Moohan/flow-bt/tree/935f6b864d91e06cfc05d1db621fa02a9db5783c/research): early probes and one-off capture decoding; many use removed AUTH_KEY or wrong commands.

No Git history has been rewritten. The active tree intentionally excludes
the superseded transcripts and prompts so agents cannot mistake them for
current tasks. Raw capture files were ignored and have not been deleted.

## Current tooling

See [research/README.md](../../research/README.md) for the consolidated
commands and their validation limits. The old raw files are not required for
the AUTH table and committed history fixture audits.
