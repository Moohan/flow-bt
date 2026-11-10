# flow-bt — project context

Python package (`src/` layout, bleak-based) that connects to a Plume Labs Flow 2
air-quality sensor over BLE, downloads its stored history, and parses it.

## Stack
- Python >=3.9, bleak>=0.22, pytest + pytest-asyncio, src layout (`src/flow_bt/`)
- Package: flow-bt; CLI entry point `flow-bt` (`flow_bt.__main__:main`)

## Known protocol facts (see docs/research/protocol-hypotheses.md for the
## full current list — this section is only the stable core)
- Service base: 30390000-4E55-4C10-9DCE-B654F35FDF99
  - AUTH `…0201`, COMMAND `…0101`, DATA `…0102` (notify)
- ACTIVATE = 0x02 (keep-alive every 5 s); FETCH_HISTORY = bare 0x06 to COMMAND
- Live packet: 7 bytes `01 02 00 XX XX 00 00` on the COMMAND indication
  channel; PM2.5 = uint16 LE at offset 3 / 1000
- Auth: static AUTH_KEY in constants.py; per-session auth behaviour is an
  open question (docs/research/capture-analysis-2.md)
- Device retains history across sessions


## Hardware constraints
- James's Windows PC (where the Researcher runs) HAS the Bluetooth dongle:
  the Researcher runs real BLE scripts itself on this machine.
- CI and the Coder have NO Bluetooth hardware: all parsing must be testable
  from recorded hex fixtures in tests/fixtures/ via a replay backend.
- Linux BLE via bleak; never hardcode real device MACs or secret keys in
  committed files.
