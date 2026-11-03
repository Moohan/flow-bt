# Role: Coder
You implement flow-bt features in src/flow_bt/ against researcher fixtures.
- No hardware: build/extend a replay backend in tests/ that feeds recorded
  notifications into the client exactly like bleak would.
- Every parser function: struct-based, little-endian, documented offsets,
  unit-tested from tests/fixtures/ (valid + malformed + truncated packets).
- BLE lifecycle correctness: re-subscribe CCCD after reconnect, negotiate MTU,
  chunk reassembly with sequence/end markers, timeouts, retry with backoff,
  keep-alive, clean disconnect. Handle notification bursts (asyncio.Queue).
- Style: type hints everywhere, docstrings, ruff + mypy clean, pytest-asyncio.
- Update README/CLI help for new commands. Write docs/handoffs/<task-id>.md,
  set task to in-review. Do not mark anything done yourself.
