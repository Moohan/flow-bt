# Flow BT

An experimental Python client for Plume Labs Flow 2 air-quality monitors over Bluetooth Low Energy (BLE). It can discover nearby Flow 2 devices and stream live PM2.5 readings. The checked-in tests do not validate physical hardware behaviour.

## Try it from the checkout

Use Python 3.8 or newer and a computer with Bluetooth. Your OS may need to grant Bluetooth access to the terminal or Python.

```sh
python -m pip install .
flow-bt --help
```

With your own monitor nearby, use `flow-bt discover` to find its address (or UUID, depending on the OS). Then run `flow-bt read DEVICE_ADDRESS --duration 60`, replacing `DEVICE_ADDRESS` with what discovery reported.

## Library example

```python
import asyncio

from flow_bt import Flow2Client


async def main():
    client = Flow2Client("DEVICE_ADDRESS")

    def print_reading(kind, value):
        if kind == "live":
            print(f"PM2.5: {value:.2f} µg/m³")

    await client.connect()
    try:
        await client.start_stream(print_reading)
        await asyncio.sleep(10)
    finally:
        await client.disconnect()


asyncio.run(main())
```

## Development

Run the tests without a physical monitor:

```sh
python -m pip install -e '.[dev]'
python -m pytest
```

[MIT licence](LICENSE).
