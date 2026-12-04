# flow-bt — project context

Python package (`src/` layout, bleak-based) that connects to a Plume Labs Flow 2
air-quality sensor over BLE, downloads its stored history, and parses it.

## Stack
- Python >=3.11, bleak>=0.19, pytest + pytest-asyncio, src layout (`src/flow_bt/`)
- Package: flow-bt; CLI entry point `flow-bt` (`flow_bt.__main__:main`)

## Runtime environment (this machine)
- Windows 11, PowerShell. There is NO bash and NO Linux tooling: never use
  2>/dev/null, &&, ls -la, or grep/sed pipelines in shell commands. Use
  PowerShell: Get-ChildItem, Select-String, and ; instead of &&.
- Repo: C:\Users\james\flow-bt. Python 3.14 on PATH. flow-bt installed
  editable, so import flow_bt works from anywhere. bleak 3.0.2 (WinRT).
- Bluetooth dongle attached to THIS PC: the Researcher runs real BLE scripts
  here and captures real output. adb: D:\platform-tools\adb.exe.
- Shell tool calls time out at 30 seconds: run long scripts via Start-Process
  with output redirected into research/captures/, then poll for the process
  to exit before reading results.

## Known protocol facts (see docs/research/protocol-hypotheses.md for the
## full current list — this section is only the stable core)
- Service base: 30390000-4E55-4C10-9DCE-B654F35FDF99
  - AUTH `…0201`, COMMAND `…0101`, DATA `…0102` (notify)
- ACTIVATE = 0x02 (keep-alive every 5 s); FETCH_HISTORY = 01 05 00 to COMMAND (fetch initiator); pagination = 06 <4-byte opaque cursor> (cursor is device-issued, cannot be synthesised — see docs/research/command-write-inventory.md)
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
