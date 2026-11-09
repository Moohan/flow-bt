# Flow BT - Flow 2 BLE Client Library

A Python client library for interacting with Flow 2 air quality monitors via Bluetooth Low Energy (BLE).

## Installation

```bash
pip install flow-bt
```

For development:

```bash
pip install -e ".[dev]"
```

## Usage

```python
import asyncio
from flow_bt import Flow2Client

async def main():
    client = Flow2Client("<device_address>")  # Your device MAC

    def on_data(msg_type, payload):
        if msg_type == "live":
            print(f"PM2.5: {payload:.2f} µg/m³")

    await client.connect()
    await client.start_stream(on_data)
    await asyncio.sleep(10)  # Stream for 10 seconds
    await client.disconnect()

asyncio.run(main())
```

## CLI

```bash
# Discover nearby devices
flow-bt discover

# Stream live data from a specific device
flow-bt read <device_address> --duration 60
```

## Testing without Bluetooth hardware

All tests run without BLE hardware using a replay backend that feeds recorded
notifications into the client exactly as bleak would:

```bash
python -m pytest
```

Research captures from real hardware live in `tests/fixtures/*.hex`.  Note that
the current device under test emits zero DATA notifications under tested
conditions (see `docs/research/`), so the replay backend is validated against
synthetic live packets plus the empty research fixtures.

## Code quality

- `ruff check src/ tests/` — linting
- `mypy src/ tests/ --ignore-missing-imports` — type checking
- `python -m pytest` — test suite

## License

MIT License