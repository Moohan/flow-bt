"""Explicit, opt-in hardware probe using the documented Flow 2 sequence.

Writes raw channel-labelled events to ignored research/captures/. No
automatic ablations, pairing, mailbox replay or guessed pagination writes.
The app must release its connection before a PC probe.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

from bleak import BleakClient, BleakScanner

from flow_bt.constants import (
    CMD_ACTIVATE,
    CMD_FETCH_HISTORY,
    CMD_STATUS_PREAMBLE,
    UUID_AUTH,
    UUID_COMMAND,
    UUID_DATA,
    build_auth_payload,
)

CAPTURES = Path(__file__).resolve().parent / "captures"


class Capture:
    def __init__(self, handle: TextIO) -> None:
        self.handle = handle

    def event(self, kind: str, **fields: object) -> None:
        row = {"utc": datetime.now(UTC).isoformat(),
               "monotonic": time.monotonic(), "kind": kind, **fields}
        self.handle.write(json.dumps(row) + "\n")
        self.handle.flush()

    def notification(self, channel: str, data: bytearray) -> None:
        self.event(
            "notification", channel=channel, size=len(data), hex=bytes(data).hex()
        )


async def probe(address: str, mode: str, seconds: float, capture: Capture,
                *, preamble_wait: float = 15.0) -> None:
    device = await BleakScanner.find_device_by_address(address, timeout=20.0)
    if device is None:
        raise RuntimeError("Device not found; wake it and release the phone connection")
    # WinRT can return stale services. Request fresh discovery on Windows.
    async with BleakClient(
        device, timeout=20.0, winrt={"use_cached_services": False}
    ) as client:
        capture.event("connected", mtu=client.mtu_size)
        for service in client.services:
            for characteristic in service.characteristics:
                capture.event("gatt", service=service.uuid, uuid=characteristic.uuid,
                              handle=characteristic.handle,
                              properties=characteristic.properties)
                for descriptor in characteristic.descriptors:
                    capture.event(
                        "descriptor", characteristic=characteristic.uuid,
                        uuid=descriptor.uuid, handle=descriptor.handle,
                    )
        if mode == "gatt":
            return
        if mode == "mailbox":
            value = await client.read_gatt_char(UUID_AUTH)
            capture.event("mailbox", size=len(value), hex=bytes(value).hex())
            return

        def data_callback(sender: object, data: bytearray) -> None:
            capture.notification("DATA", data)

        def command_callback(sender: object, data: bytearray) -> None:
            capture.notification("COMMAND", data)

        await client.start_notify(UUID_DATA, data_callback)
        await client.start_notify(UUID_COMMAND, command_callback)

        async def write(uuid: str, value: bytes) -> None:
            capture.event("write", channel="AUTH" if uuid == UUID_AUTH else "COMMAND",
                          size=len(value), hex=value.hex())
            async with asyncio.timeout(10):
                await client.write_gatt_char(uuid, value, response=True)
            capture.event("write-accepted")

        await write(UUID_AUTH, build_auth_payload(int(time.time())))
        await write(UUID_COMMAND, CMD_ACTIVATE)
        await write(UUID_COMMAND, CMD_STATUS_PREAMBLE)
        if mode == "history":
            # R13 waited 15 seconds but received no 05; this is a fixed
            # observation window, not a mandatory readiness indication.
            await asyncio.sleep(preamble_wait)
            await write(UUID_COMMAND, CMD_FETCH_HISTORY)
            await asyncio.sleep(seconds)
        else:
            deadline = time.monotonic() + seconds
            while (remaining := deadline - time.monotonic()) > 0:
                await asyncio.sleep(min(5.0, remaining))
                if time.monotonic() < deadline:
                    await write(UUID_COMMAND, CMD_ACTIVATE)
        capture.event("observation-ended", complete_history=False)


def duration(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError("duration must be finite and positive")
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["gatt", "mailbox", "live", "history"])
    parser.add_argument("--address", required=True, help="Device address (not logged)")
    parser.add_argument("--seconds", type=duration, default=60.0)
    parser.add_argument("--preamble-wait", type=duration, default=15.0)
    args = parser.parse_args()
    CAPTURES.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    path = CAPTURES / f"probe_{args.mode}_{stamp}.jsonl"
    with path.open("x", encoding="utf-8") as handle:
        capture = Capture(handle)
        try:
            asyncio.run(probe(args.address, args.mode, args.seconds, capture,
                              preamble_wait=args.preamble_wait))
        except KeyboardInterrupt:
            capture.event("interrupted")
            return 130
        except Exception as exc:
            # Exception messages can contain device identifiers. Keep the
            # class only in the capture; users can inspect locally.
            fields: dict[str, object] = {"error_type": type(exc).__name__}
            code = getattr(exc, "error_code", None)
            if isinstance(code, int):
                fields["error_code"] = code
            capture.event("error", **fields)
            print(f"Probe failed: {type(exc).__name__}; see {path.name}")
            return 1
    print(f"Saved {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
