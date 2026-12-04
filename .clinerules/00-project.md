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

## Known protocol facts
Read docs/research/protocol.md, auth-value-structure.md, history-record-layout.md,
and dead-ends.md before designing experiments. The static AUTH_KEY and bare
06 fetch model are obsolete. Use fresh time fields, subscribe DATA + COMMAND
before writes, send 02/03 then 01 05 00. Record types, cursor derivation and
completion remain unknown. Never claim a complete export from silence alone.

## Hardware constraints
- James's Windows PC (where the Researcher runs) HAS the Bluetooth dongle:
  the Researcher can run real BLE scripts when the adapter and device are available.
- CI and the Coder have NO Bluetooth hardware: all parsing must be testable
  from recorded hex fixtures in tests/fixtures/ via a replay backend.
- Linux BLE via bleak; never hardcode real device MACs or secret keys in
  committed files.
