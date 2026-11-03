# flow-bt — project context

Python package (`src/` layout, bleak-based) that connects to a Plume Labs Flow 2
air-quality sensor over BLE, downloads its stored history, and parses it.

## Stack
- Python >=3.9, bleak>=0.22, pytest + pytest-asyncio, src layout (`src/flow_bt/`)
- Package: flow-bt; CLI entry point `flow-bt` (`flow_bt.__main__:main`)

## Known protocol facts (validated against hardcoded constants.py)
- Custom service base: 30390000-4E55-4C10-9DCE-B654F35FDF99
  - AUTH char `…0201`, COMMAND char `…0101`, DATA char `…0102` (notify)
- Auth: write 8-byte AUTH_KEY to AUTH char after connect
- Commands: ACTIVATE = 0x02 (also keep-alive every 5 s), FETCH_HISTORY = 01 05 00
- Live packet: 20 bytes; PM2.5 = little-endian float32 at offset 8
- Battery: standard 0x2A19

## Current state / known gaps
- connect/auth + live stream WORK
- fetch_history sends the command but notifications are forwarded raw:
  no chunk reassembly (MTU), no record framing, no history parsing, no progress/timeout

## Hard constraints
- CI and coders have NO Bluetooth hardware: all parsing must be testable from
  recorded hex fixtures in tests/fixtures/ via a replay backend
- Linux BLE via bleak; never hardcode real device MACs in tests
- Don't break the existing public API (Flow2Client.connect/start_stream/fetch_history)
  without an ADR in docs/decisions/
