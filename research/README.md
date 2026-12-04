# Research tools

Install the project and dev dependencies, then run from the repository root.
Read [current protocol evidence](../docs/research/protocol.md) and the
[dead-end register](../docs/research/dead-ends.md) before hardware work.

| Tool | Use |
|---|---|
| `python -m research.auth_timestamp_rederivation` | Verify all 17 tabulated historical AUTH values plus the R13 generated vector against the two time fields; no raw files required |
| `python -m research.audit_history --channels` | Reproduce framing diagnostics and COMMAND counts, optionally summarise unmapped candidate types; pass fixture paths and explicit `--ts-hi` for new data |
| `python -m research.capture_analysis CAPTURE --format r10 --connection 0x41 --timeline` | Inspect captured ATT values and length consistency on a selected connection; separate standard, R10 recovered and Nov 9 prefixed layouts |
| `python -m research.probe history --address DEVICE` | Explicit real-device positive-control attempt; capture channel-labelled raw events with the known sequence; `gatt` and `mailbox` are read-only, `live` collects live indications |

Capture analysis is deliberately conservative: it does not reassemble ACL
continuations or mark length-mismatched Nov 9 packets as complete. The old
Nov 5 pcapng was heavily truncated; inspect with Wireshark/tshark and the
[pinned original extraction analysis](https://github.com/Moohan/flow-bt/tree/935f6b864d91e06cfc05d1db621fa02a9db5783c/research)
if exact reproduction of that historical format is necessary. The current
capture tool is tested with synthetic HCI records, not the unavailable
gitignored raw captures. The committed fixtures remain unchanged.

Select a single connection lifetime with `--start-seconds` and
`--end-seconds` (relative to the first capture record). These are required for
Nov 9 and all exports. Observed successful connect/disconnect events prevent
combining reused handles; missing HCI events still require human verification.

The optional `--export research/captures/extracted.hex` exports only
length-consistent DATA notifications plus COMMAND writes, never overwrites
an existing file, and cannot write into committed fixture directories.
For channel identity and partial records keep the original capture and
timeline; a DATA-only fixture cannot represent every event.

Hardware probes require the device in range and released by the phone,
and may change device time or download state. Never run them in CI.
The new probe uses the production constants and verified R13 command
sequence; its sequence and channel routing are mock-tested, not hardware-validated. No guessed cursor writes or
automatic ablations. Capture output remains ignored; review and anonymise
before promoting anything to tests/fixtures. Discover devices with
`flow-bt discover`.

All removed scripts remain recoverable in the
[pre-consolidation commit](https://github.com/Moohan/flow-bt/tree/935f6b864d91e06cfc05d1db621fa02a9db5783c/research).
They include obsolete static-key probes, failed mailbox/pairing variants,
duplicate packet decoders, one-off debugging scripts and machine-specific
paths; do not run them as current instructions.
