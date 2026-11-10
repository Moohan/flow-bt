#!/usr/bin/env python3
"""
research/pairing_probe.py — Test whether bleak ``client.pair()`` (WinRT
bonding/encryption, bleak 3.0.2) unlocks Flow 2 history download.

This is a REAL hardware experiment: this Windows PC has the Bluetooth dongle
attached and solo access to the sensor (phone Bluetooth OFF). The no-hardware
rule applies only to CI and replay tests, not to research scripts run here.

Main config (pair() BEFORE any auth or command writes):
  1. Scan for Flow 2 (service UUID base 30390000-... or name contains FLOW)
  2. Connect (BleakClient, 20 s timeout)
  3. await client.pair()  -> log the pairing result
  4. Write static AUTH_KEY to AUTH (response=True)
  5. Subscribe to every notifiable/indicatible characteristic
  6. Write bare 0x06 (FETCH_HISTORY) to COMMAND (response=True)
  7. Capture 60 s of notifications (ts, handle, size, hex)
  8. Save run log to research/captures/ (gitignored *.log)
  9. Save captured notifications as a fixture (tests/fixtures/, NO MAC inside)

If client.pair() raises: log the exact error, then try two variants on fresh
connections:
  Variant A: connect -> write AUTH_KEY -> pair() -> subscribe -> 0x06 -> capture
             (pairing after connect but before subscribing; auth written before pair)
  Variant B: connect -> pair() -> [no auth write] -> subscribe -> 0x06 -> capture
             (pairing alone; maybe pairing is what the device wants before history)

Research-only script (research/, never in src/). Run log ONLY to research/captures/.
No MAC or AUTH value is written to any committed file. The fixture contains no MAC.

Usage:  python research/pairing_probe.py
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from bleak import BleakScanner, BleakClient
from bleak.exc import BleakError

from flow_bt.constants import (
    AUTH_KEY,
    CMD_FETCH_HISTORY,
    UUID_AUTH,
    UUID_COMMAND,
    UUID_DATA,
    UUID_BATTERY,
)

LOG_DIR = Path("research/captures")
FIXTURE_DIR = Path("tests/fixtures")
LOG_DIR.mkdir(parents=True, exist_ok=True)
FIXTURE_DIR.mkdir(parents=True, exist_ok=True)

FLOW_SERVICE_BASE = "30390000-4E55-4C10-9DCE-B654F35FDF99"
CAPTURE_SECONDS = 60.0
CONNECT_TIMEOUT = 20.0

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("pairing_probe")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def session_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")


class Capture:
    """Collect every notification/indication plus the run log for one config."""

    def __init__(self, label: str, data_handle: Optional[int] = None) -> None:
        self.label = label
        self.data_handle = data_handle
        self.events: list[dict] = []  # all notifications/indications
        self.data_notifications: list[dict] = []
        self.run_log: list[str] = []
        self.pairing_result: Optional[str] = None
        self.pairing_error: Optional[str] = None

    def log(self, msg: str) -> None:
        line = f"[{now_iso()}] {msg}"
        self.run_log.append(line)
        logger.info(msg)

    def record(self, handle: int, data: bytes) -> None:
        data_bytes = bytes(data)
        event = {
            "ts": now_iso(),
            "handle": handle,
            "size": len(data_bytes),
            "hex": data_bytes.hex(" "),
        }
        self.events.append(event)
        self.log(f"NOTIFY handle={handle} size={len(data_bytes)} {data_bytes.hex(' ')}")
        if handle == self.data_handle:
            self.data_notifications.append(event)


class PairingProbe:
    def __init__(self, capture: Capture) -> None:
        self.capture = capture
        self.data_handle: Optional[int] = None

    async def find_device(self):
        print("Scanning 8 seconds for Flow 2 ...")
        pairs = await BleakScanner.discover(timeout=8.0, return_adv=True)
        for d, adv in pairs.values():
            uuids = [u.lower() for u in (adv.service_uuids or [])]
            name = d.name or ""
            if FLOW_SERVICE_BASE.lower() in uuids or "FLOW" in name.upper():
                return d
        for d, adv in pairs.values():
            if d.name and "FLOW" in d.name.upper():
                return d
        return None

    def make_handler(self, handle: int):
        def handler(sender, data) -> None:
            self.capture.record(handle, bytes(data))

        return handler

    async def run_config(
        self, address: str, pair_before_auth: bool, write_auth: bool
    ) -> bool:
        cap = self.capture
        cap.log(f"=== CONFIG pair_before_auth={pair_before_auth} write_auth={write_auth} ===")
        async with BleakClient(address, timeout=CONNECT_TIMEOUT) as client:
            cap.log("Connected.")
            for service in client.services:
                for ch in service.characteristics:
                    uuid_l = str(ch.uuid).lower()
                    if uuid_l == UUID_AUTH.lower():
                        cap.log(f"AUTH handle={ch.handle} props={sorted(ch.properties)}")
                    elif uuid_l == UUID_DATA.lower():
                        self.data_handle = ch.handle
                        cap.data_handle = ch.handle
                        cap.log(f"DATA handle={ch.handle} props={sorted(ch.properties)}")
                    elif uuid_l == UUID_COMMAND.lower():
                        cap.log(f"COMMAND handle={ch.handle} props={sorted(ch.properties)}")
                    elif uuid_l == UUID_BATTERY.lower():
                        cap.log(f"BATTERY handle={ch.handle} props={sorted(ch.properties)}")
            if pair_before_auth:
                try:
                    cap.log("Calling client.pair() before auth/commands ...")
                    await client.pair()
                    cap.pairing_result = "OK"
                    cap.log("client.pair() returned OK (link paired/encrypted).")
                except BleakError as e:
                    cap.pairing_error = str(e)
                    cap.log(f"client.pair() FAILED (BleakError): {e}")
                    return False
                except Exception as e:
                    cap.pairing_error = f"{type(e).__name__}: {e}"
                    cap.log(f"client.pair() raised {type(e).__name__}: {e}")
                    return False
            if write_auth:
                try:
                    await client.write_gatt_char(UUID_AUTH, AUTH_KEY, response=True)
                    cap.log("Wrote static AUTH_KEY to AUTH (accepted).")
                except Exception as e:
                    cap.log(f"Auth write FAILED: {e}")
            if not pair_before_auth:
                try:
                    cap.log("Calling client.pair() after auth, before subscribing ...")
                    await client.pair()
                    cap.pairing_result = "OK"
                    cap.log("client.pair() returned OK.")
                except BleakError as e:
                    cap.pairing_error = str(e)
                    cap.log(f"client.pair() FAILED (BleakError): {e}")
                    return False
                except Exception as e:
                    cap.pairing_error = f"{type(e).__name__}: {e}"
                    cap.log(f"client.pair() raised {type(e).__name__}: {e}")
                    return False
            subscribed: list[int] = []
            for service in client.services:
                for ch in service.characteristics:
                    props = set(ch.properties)
                    if "notify" in props or "indicate" in props:
                        try:
                            await client.start_notify(ch, self.make_handler(ch.handle))
                            subscribed.append(ch.handle)
                            cap.log(
                                f"Subscribed handle={ch.handle} uuid={ch.uuid} props={sorted(props)}"
                            )
                        except Exception as e:
                            cap.log(f"Failed to subscribe handle={ch.handle}: {e}")
            cap.log(f"Subscribed to {len(subscribed)} characteristic(s): {subscribed}")
            try:
                await client.write_gatt_char(UUID_COMMAND, CMD_FETCH_HISTORY, response=True)
                cap.log("COMMAND WRITE: 06 FETCH_HISTORY (response=True)")
            except Exception as e:
                cap.log(f"COMMAND WRITE 06 FAILED: {e}")
            cap.log(f"Capturing for {CAPTURE_SECONDS:.0f}s ...")
            await asyncio.sleep(CAPTURE_SECONDS)
            cap.log(
                f"Capture complete. Notifications={len(cap.events)} "
                f"DATA={len(cap.data_notifications)}"
            )
        return len(cap.data_notifications) > 0

    async def save_outputs(self) -> None:
        cap = self.capture
        ts = session_id()
        log_path = LOG_DIR / f"pairing_probe_{cap.label}_{ts}.log"
        log_path.write_text("\n".join(cap.run_log) + "\n", encoding="utf-8")
        print(f"Run log: {log_path}")

        if cap.data_notifications:
            fixture_path = FIXTURE_DIR / f"history_pairing_probe_{cap.label}_{ts}.hex"
            lines = [
                "# Flow 2 PAIRING PROBE fixture (raw hardware capture)",
                f"# Session: {session_id()}",
                "# Device address: discovered by scan (not recorded in fixture)",
                f"# Config: {cap.label}",
                f"# Pairing result: {cap.pairing_result}",
                f"# Pairing error: {cap.pairing_error}",
                "# Command: FETCH_HISTORY 06 written to COMMAND …0101 (response=True)",
                "# No MAC or AUTH value inside this file.",
                "",
                "--- NOTIFICATIONS ---",
                "",
            ]
            for e in cap.events:
                lines.append(
                    f"[{e['ts']}] handle={e['handle']} size={e['size']:02d} {e['hex']}"
                )
            lines.append("")
            lines.append(f"# Total notifications captured: {len(cap.events)}")
            lines.append(f"# DATA notifications: {len(cap.data_notifications)}")
            fixture_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print(
                f"FIXTURE SAVED: {fixture_path} "
                f"({len(cap.events)} notifications, {len(cap.data_notifications)} DATA)"
            )
        else:
            print("No DATA notifications captured; no fixture saved.")


async def main() -> None:
    probe = PairingProbe(Capture("main"))
    device = await probe.find_device()
    if device is None:
        print("No Flow 2 device found in range.")
        return
    address = device.address
    print(f"Found Flow 2: {address}")
    probe.capture.log(f"Found Flow 2 device: {address}")

    flowed = await probe.run_config(address, pair_before_auth=True, write_auth=True)
    await probe.save_outputs()
    print(f"\nMain config history flows: {flowed}")
    print(f"Main config pairing result: {probe.capture.pairing_result}")
    print(f"Main config pairing error: {probe.capture.pairing_error}")

    if not flowed and probe.capture.pairing_error:
        print("\nPairing errored in main config; trying variants ...")
        probe_a = PairingProbe(Capture("variantA_auth_then_pair"))
        flowed_a = await probe_a.run_config(address, pair_before_auth=False, write_auth=True)
        await probe_a.save_outputs()
        probe_b = PairingProbe(Capture("variantB_pair_no_auth"))
        flowed_b = await probe_b.run_config(address, pair_before_auth=False, write_auth=False)
        await probe_b.save_outputs()
        print(f"\nResults: main={flowed} variantA={flowed_a} variantB={flowed_b}")
        print(f"variantA pairing: {probe_a.capture.pairing_result} err={probe_a.capture.pairing_error}")
        print(f"variantB pairing: {probe_b.capture.pairing_result} err={probe_b.capture.pairing_error}")
    else:
        print("\nPairing did not error; no variants needed.")


if __name__ == "__main__":
    asyncio.run(main())
