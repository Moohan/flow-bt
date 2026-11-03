# TASKS — flow-bt agent board (PM-owned)
   ID | Task | Role | Status | Notes |
 |----|------|------|--------|-------|
 | R1 | Dump full GATT table + verify auth on hardware | Researcher | todo | fixture: gatt-dump.md |
 | R2 | Record live stream packets | Researcher | todo | tests/fixtures/live_*.hex |
 | R3 | Capture full history download (all notifications, sizes, timing) after 01 05 00; find framing/end marker, MTU | Researcher | todo | the core unknown |
 | R4 | Reverse history record layout (fields, offsets, endianness, units, timestamps, checksum?) | Researcher | todo | blocked on R3 |
 | R5 | Edge cases: pairing/bonding, reconnect, mid-download disconnect, max history | Researcher | todo | |
 | C1 | Replay backend + fixture loader in tests/ | Coder | todo | unblocks all C work |
 | C2 | Transport: notification reassembly, download state machine, progress, timeout/retry/reconnect | Coder | todo | needs R3 |
 | C3 | Parsers: live + history records -> dataclasses | Coder | todo | needs R4 + C1 |
 | C4 | CLI: `flow-bt history <addr> --out file.csv/json` | Coder | todo | needs C2+C3 |
 | C5 | Packaging: README, ruff/mypy config, GH Actions CI, pre-commit | Coder | todo | |
 | RV | Review gate on each task | Reviewer | todo | per 01-workflow.md |
