# flow-bt — Flow 2 BLE client library

A Python client library (and CLI) for connecting to a Plume Labs Flow 2
air-quality sensor over Bluetooth Low Energy, authenticating, downloading its
stored history, and parsing it into timestamped records. All parsing is
testable without Bluetooth hardware via a replay backend that feeds recorded
notifications into the client exactly as bleak would.

## Installation

Python 3.11 or later is required; CI tests Python 3.11–3.14.

```bash
pip install flow-bt
```

For development:

```bash
pip install -e ".[dev]"
```

## Usage

### Python API

```python
import asyncio
from flow_bt import Flow2Client

async def main() -> None:
    def on_data(msg_type: str, payload: float | bytes | None) -> None:
        if msg_type == "live" and isinstance(payload, float):
            print(f"PM2.5: {payload:.2f} µg/m³")

    async with Flow2Client("<device_address>") as client:
        await client.start_stream(on_data)
        await asyncio.sleep(10)
        result = await client.fetch_history()
        print(result.termination, len(result.data))

asyncio.run(main())
```

A discovered Bleak `BLEDevice` can also be passed directly, avoiding an
implicit address-based discovery. The context manager connects and cleans up;
`is_connected` reports an authenticated connection. Public package errors
inherit from `Flow2Error` and are importable from `flow_bt`.

`connect()` performs the proven R13 sequence: subscribe to DATA + COMMAND,
write a fresh 8-byte time-payload AUTH value (Unix seconds + ms since UTC
midnight), then the `0x02`/`0x03` COMMAND preamble. `fetch_history()` writes
`01 05 00` and reassembles every DATA notification in delivery order during the
request, re-requesting on stall. A silence timeout or deadline ends the
attempt; neither proves that all stored history has been retrieved. DATA
has no verified live/history discriminator or completion marker. A delayed
tail can arrive after the attempt ends; live-shaped DATA during a fetch is
preserved rather than guessed at. Disconnect and reconnect before another
fetch to avoid accepting queued bytes from the previous request.
The returned `HistoryDownload` contains immutable raw bytes, a termination
reason (`silence`, `deadline` or `disconnected`) and the last status hint.
Legacy history callbacks remain available, but use the return value for
exports rather than reconstructing it from callbacks. The synchronous
callback should return promptly; its exceptions are logged without interrupting
BLE delivery. Unsolicited DATA is delivered but not accumulated in the fetch
buffer, which is released after each attempt.

### CLI

```bash
# Discover nearby Flow devices (20 s scan by default)
flow-bt discover
flow-bt discover --timeout 30

# Stream live PM2.5 readings from a device
flow-bt read <device_address> --duration 60

# Download history to CSV (default) or JSON
flow-bt history <device_address> --out history.csv
flow-bt history <device_address> --out history.json
# Explicitly opt in to a deadline/disconnection-terminated partial export:
flow-bt history <device_address> --out history.csv --allow-partial
```

History export uses the returned download result, not individual callbacks.
Deadline/disconnection and empty/unparseable data exit nonzero by default.
`--allow-partial` permits exporting received, parseable bytes after a deadline
or disconnection. Output is replaced only after a successful write; nonfinite
parsed values are represented as JSON null or empty CSV cells.

Errors (device unreachable, auth-write failure, adapter problems) print a
one-line message and exit 1; unexpected exceptions still show the traceback.
Ctrl+C during any command disconnects cleanly, prints "Interrupted.", and
exits 130.

## Protocol summary (from real-device captures)

- **Service base:** `30390000-4E55-4C10-9DCE-B654F35FDF99`
  - AUTH `30390201-…`, COMMAND `30390101-…`, DATA `30390102-…`
- **Auth:** per-connection time-payload, not a static key — 8 bytes:
  `unix_seconds` (uint32 LE) + `ms_since_UTC_midnight` (uint32 LE), derived
  from one clock sample so `ms_today // 1000 == unix_seconds % 86400`
  (verified on real hardware in research R13). The obsolete static `AUTH_KEY`
  is no longer used.
- **History fetch:** `01 05 00` on COMMAND starts the DATA stream; the device
  pushes DATA notifications in MTU-limited chunks. Pagination uses
  `06 <4-byte cursor>`, whose origin and derivation are unknown. The client retries
  `01 05 00` when the flow stalls; this is not validated pagination.
- **Live readings:** 7-byte packet `01 02 00 XX XX 00 00` on the COMMAND
  indication channel; PM2.5 = uint16 LE at offset 3 / 1000 µg/m³.
- **Candidate history record layout** (`docs/research/history-record-layout.md`):
  `[type:1][timestamp:4 LE][value:4 LE float32][extra:N]`; timestamps are
  Unix-epoch seconds accepted in a dynamic plausibility window (floor Sept
  2020, +48 h future tolerance) so old captures keep parsing.

## Known limitations

- History pagination parameters are opaque; their origin and derivation
  remain unknown. Stall retries are not proven pagination.
- `05 <LE-uint32>` COMMAND indications (captured values 13–717) are progress
  hints; their exact semantics are undetermined, so they are logged only and
  never used as a hard end-of-download signal.
- Whether the AUTH ms field is UTC- or local-time-based is open (all captures
  are November UK, where they coincide).
- Record type codes are **UNMAPPED** to channels/units — see the research board.

## Evidence and research

Start with the [canonical protocol reference](docs/research/protocol.md),
[AUTH evidence](docs/research/auth-value-structure.md),
[history framing audit](docs/research/history-record-layout.md), and
[failed experiments](docs/research/dead-ends.md). The
[capture provenance index](docs/research/evidence.md) preserves links to
historical reports and the [research board](docs/TASKS.md) tracks open work.

Recorded notifications live in `tests/fixtures/*.hex` (no MACs or secrets).

## Cline development harness

See [orchestration/README.md](orchestration/README.md) for the local role-routed
Cline + LiteLLM workflow, independent review and bounded unattended runs.

## Testing without Bluetooth hardware

All tests run without BLE hardware using a replay backend that feeds recorded
notifications into the client exactly as bleak would:

```bash
python -m pytest
```

## Code quality

- `ruff check src/ tests/` — linting
- `mypy src/ tests/ --ignore-missing-imports` — type checking
- `python -m pytest` — test suite

## License

MIT License