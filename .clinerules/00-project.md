# Flow BT: shared project rules

Python 3.11+ / Bleak >=0.19, src layout, pytest/pytest-asyncio, Ruff and mypy.
Goal: reliable Flow 2 connection, live measurements, raw history retrieval,
verified decoding and stable Python API; Home Assistant integration comes
after the core is dependable.

## Read before work

- docs/TASKS.md: current priorities and dependencies
- docs/research/protocol.md: demonstrated sequence and uncertainty
- docs/research/history-record-layout.md: framing evidence
- docs/research/dead-ends.md: failed experiments and retired assumptions
- research/README.md: maintained tools

Do not rediscover the static AUTH key, bare 06 trigger, or mandatory
pairing hypotheses. The proven sequence is subscribe DATA and COMMAND,
fresh time fields, 02, 03, 01 05 00. Pagination and completion are not
proved; channel assignments require independent evidence. No guessed
commands, no fabricated captures or hardware results.

## Actual environment

The hardware workstation has historically been Windows 11 / PowerShell,
Python 3.14 and a WinRT BLE adapter, with the checkout at
`C:\Users\james\flow-bt`. Discover the actual environment; do not assume
paths, adapter access, installed versions, or an available phone. On Windows
use PowerShell syntax. GitHub CI is hardware-free. The LiteLLM router runs
separately; keep the already configured OpenAI-compatible Cline provider.
Never copy credentials, device identifiers or raw capture data into prompts,
tracked files or PR comments. Local logs and captures remain ignored.

Use an editable dev installation (`python -m pip install -e ".[dev]"`).
Run bounded shell commands; for longer local captures use a single supervised
process, wait for its actual exit, record exit code and check output. Never
start a second hardware process while one might still be running.
