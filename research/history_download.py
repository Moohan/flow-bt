#!/usr/bin/env python3
"""
Research script R3: Capture the full Flow 2 history download after
CMD_FETCH_HISTORY (01 05 00) and record every DATA notification.

Purpose
-------
Determine the history-download framing: MTU (largest single notification),
whether notifications arrive in chunks, whether there is a framing/end
marker, record boundaries, total bytes, and timing between notifications.

This script is designed to be run on real hardware with a Flow 2 device.
It takes the device address as a CLI argument only -- no MAC is ever
hardcoded, and none is written into the fixture file.

What it does
------------
1. Connects to the device (bleak, 20 s timeout).
2. Discovers services and locates AUTH (…0201), COMMAND (…0101), DATA (…0102).
3. Writes AUTH_KEY (response=True) to AUTH; aborts if this fails.
4. Subscribes to DATA notifications (CCCD enabled) before any history command.
5. Sends CMD_FETCH_HISTORY (01 05 00) to COMMAND (response=True) and records
   the write (timestamp + bytes).
6. Captures every DATA notification (timestamp, size, hex, one per line) for
   a configurable window, optionally stopping early on a silence timeout.
7. Reports: notification count, sizes (practical MTU upper bound),
   inter-notification timing, and how the download ended.
8. Disconnects cleanly and writes tests/fixtures/history_<session>.hex.

Usage (real hardware required):
    python research/history_download.py <device_address> [capture_seconds]

Example:
    python research/history_download.py <device_address> 90

The device address is passed via argv and is NOT recorded in the fixture.

Fixture format (tests/fixtures/history_<session>.hex):
    - Comment lines starting with '#' describe the session/command.
    - A line '--- NOTIFICATIONS ---' separates the header from notifications.
    - Each notification is one line:  [ISO8601 ts] SIZE h1 h2 ... hN
    - Trailing summary lines give count, max size, timing, end reason.

Note: requires bleak and a Bluetooth adapter. Never hardcode a real MAC
address into tests/fixtures/ - the address is passed as a CLI arg only.
"""

import argparse
import asyncio
import os
import sys
from datetime import datetime, timezone
from typing import List, Optional

from bleak import BleakClient

from src.flow_bt.constants import (
    AUTH_KEY,
    CMD_FETCH_HISTORY,
    UUID_AUTH,
    UUID_COMMAND,
    UUID_DATA,
)

FIXTURE_DIR = "tests/fixtures"
CAPTURE_SECONDS_DEFAULT = 90.0
SILENCE_TIMEOUT_DEFAULT = 15.0  # s with no notification -> treat download as ended
KEEP_ALIVE_INTERVAL_DEFAULT = 0.0  # disabled during history download by default
CONNECT_TIMEOUT = 20.0


def hex_line(data: bytes, timestamp: Optional[datetime] = None) -> str:
    """Format bytes as a single hex line: [ts] SIZE hex..hex"""
    ts_prefix = f"[{timestamp.isoformat()}] " if timestamp else ""
    return f"{ts_prefix}{len(data):02d} {data.hex(' ')}"


def session_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")


def fixture_path() -> str:
    os.makedirs(FIXTURE_DIR, exist_ok=True)
    return os.path.join(FIXTURE_DIR, f"history_{session_id()}.hex")


class HistoryRecorder:
    """Capture every DATA notification during a Flow 2 history download."""

    def __init__(
        self,
        address: str,
        seconds: float,
        silence_timeout: float,
        keep_alive_interval: float,
    ) -> None:
        self.address = address
        self.seconds = seconds
        self.silence_timeout = silence_timeout
        self.keep_alive_interval = keep_alive_interval
        self.client: Optional[BleakClient] = None
        self.gatt_lines: List[str] = []
        self.notifications: List[dict] = []
        self.command_write: Optional[dict] = None
        self.phase_notes: List[str] = []
        self._last_notification_mono: Optional[float] = None
        self._stop = asyncio.Event()
        self._last_notification_mono: Optional[float] = None
        self._stop = asyncio.Event()

    # ------------------------------------------------------------------ #
    # Connection / discovery / auth
    # ------------------------------------------------------------------ #
    async def connect(self) -> None:
        print(f"[+] Connecting to {self.address} ...")
        self.client = BleakClient(self.address, timeout=CONNECT_TIMEOUT)
        await self.client.connect()
        print("[+] Connected successfully")

    async def disconnect(self) -> None:
        if self.client and self.client.is_connected:
            print("[+] Disconnecting ...")
            await self.client.disconnect()
            print("[+] Disconnected")

    async def discover_services(self) -> None:
        print("[+] Discovering services ...")
        services = list(self.client.services)
        print(f"[+] Found {len(services)} services")
        self.gatt_lines.append("# GATT SERVICES (relevant characteristics)")
        for svc in services:
            for ch in svc.characteristics:
                if str(ch.uuid).lower() in (
                    str(UUID_AUTH).lower(),
                    str(UUID_COMMAND).lower(),
                    str(UUID_DATA).lower(),
                ):
                    self.gatt_lines.append(
                        f"  CHAR {ch.uuid} handle={ch.handle} "
                        f"properties={','.join(ch.properties)} svc={svc.uuid}"
                    )
        for line in self.gatt_lines[1:]:
            print("   " + line)

    async def authenticate(self) -> bool:
        print("[+] Writing AUTH_KEY to AUTH characteristic (response=True) ...")
        try:
            await self.client.write_gatt_char(UUID_AUTH, AUTH_KEY, response=True)
            print("[+] AUTH_KEY accepted")
            return True
        except Exception as exc:  # pragma: no cover - hardware dependent
            print(f"[-] AUTH_KEY write failed: {exc}")
            return False

            print(f"[-] AUTH_KEY write failed: {exc}")
            return False

    # ------------------------------------------------------------------ #
    # Notification capture
    # ------------------------------------------------------------------ #
    def _make_notification_callback(self):
        def callback(sender: int, data: bytearray) -> None:
            payload = bytes(data)
            now = datetime.now(timezone.utc)
            try:
                from asyncio import get_running_loop

                mono = get_running_loop().time()
            except Exception:  # pragma: no cover - defensive
                mono = 0.0
            record = {
                "ts_iso": now.isoformat(),
                "ts_mono": mono,
                "size": len(payload),
                "hex": payload.hex(" "),
            }
            self.notifications.append(record)
            self._last_notification_mono = mono
            delta = ""
            if len(self.notifications) > 1:
                prev = self.notifications[-2]["ts_mono"]
                delta = f" (delta={mono - prev:.3f}s)"
            print(
                f"[NOTIFY] size={len(payload):3d} "
                f"{payload.hex(' ')}{delta}"
            )

        return callback

    async def subscribe(self) -> None:
        assert self.client is not None
        # Subscribe to EVERY notifiable characteristic (capture-analysis R3:
        # "subscribe to everything notifiable"). This includes DATA, Battery,
        # and any vendor notify characteristics (e.g. 303905xx) that might
        # carry history data.
        subscribed: list[str] = []
        for svc in self.client.services:
            for ch in svc.characteristics:
                props = ",".join(ch.properties)
                if "notify" in ch.properties:
                    try:
                        await self.client.start_notify(
                            ch, self._make_notification_callback()
                        )
                        subscribed.append(f"{ch.uuid}(handle={ch.handle})")
                    except Exception as exc:
                        print(f"[!] subscribe notify {ch.uuid} failed: {exc}")
                if "indicate" in ch.properties and str(ch.uuid) == str(UUID_COMMAND):
                    try:
                        await self.client.start_notify(
                            ch, self._make_notification_callback()
                        )
                        subscribed.append(f"{ch.uuid}(handle={ch.handle},indicate)")
                    except Exception as exc:
                        print(f"[!] subscribe indicate {ch.uuid} failed: {exc}")
        print(f"[+] Subscribed to {len(subscribed)} notifiable/indicate characteristics:")
        for s in subscribed:
            print(f"    {s}")
        self.phase_notes.append(f"Subscribed to {len(subscribed)} notifiable characteristics")

    async def send_fetch_history(self) -> None:
        assert self.client is not None
        command = bytes.fromhex("010500")
        now = datetime.now(timezone.utc)
        print(f"[+] Sending FETCH_HISTORY {command.hex(' ')} to COMMAND (response=True) ...")
        await self.client.write_gatt_char(UUID_COMMAND, command, response=True)
        self.command_write = {"ts_iso": now.isoformat(), "hex": command.hex(" ")}
        print("[+] FETCH_HISTORY command written")
        self.phase_notes.append("FETCH_HISTORY 010500 written to COMMAND (response=True)")

    async def capture(self) -> str:
        """Capture notifications for the configured window.

        Returns a short string describing how the capture ended.
        """
        assert self.client is not None
        print(f"[+] Capturing notifications for {self.seconds:.0f} seconds "
              f"(silence timeout={self.silence_timeout}s) ...")
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.seconds

        while True:
            now = loop.time()
            remaining = deadline - now
            if remaining <= 0:
                return "capture window exhausted"

            if (
                self.silence_timeout > 0
                and self._last_notification_mono is not None
                and len(self.notifications) > 0
            ):
                last = self._last_notification_mono
                if now - last >= self.silence_timeout:
                    return (
                        f"silence timeout ({self.silence_timeout}s with no "
                        f"notification after {len(self.notifications)} captured)"
                    )

            wait = min(remaining, 0.5)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=wait)
            except asyncio.TimeoutError:
                pass
            if self._stop.is_set():
                return "stop requested"

    async def _keep_alive_loop(self) -> None:
        if self.keep_alive_interval <= 0:
            return
        assert self.client is not None
        try:
            while True:
                await asyncio.sleep(self.keep_alive_interval)
                if self._stop.is_set():
                    return
                if self.client and self.client.is_connected:
                    await self.client.write_gatt_char(
                        UUID_COMMAND, bytes([0x02]), response=False
                    )
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # pragma: no cover - hardware dependent
            print(f"[-] Keep-alive error: {exc}")

        except asyncio.CancelledError:
            pass
        except Exception as exc:  # pragma: no cover - hardware dependent
            print(f"[-] Keep-alive error: {exc}")

    # ------------------------------------------------------------------ #
    # Fixture output
    # ------------------------------------------------------------------ #
    def _summary_stats(self) -> List[str]:
        lines: List[str] = []
        lines.append(f"# Total notifications captured: {len(self.notifications)}")
        if self.notifications:
            sizes = [n["size"] for n in self.notifications]
            lines.append(f"# Max notification size observed: {max(sizes)}")
            lines.append(f"# Min notification size observed: {min(sizes)}")
            lines.append(f"# First notification at: {self.notifications[0]['ts_iso']}")
            lines.append(f"# Last notification at:  {self.notifications[-1]['ts_iso']}")
            if len(self.notifications) > 1:
                deltas = [
                    self.notifications[i]["ts_mono"] - self.notifications[i - 1]["ts_mono"]
                    for i in range(1, len(self.notifications))
                ]
                lines.append(
                    f"# Inter-notification gap: min={min(deltas):.3f}s "
                    f"max={max(deltas):.3f}s mean={sum(deltas) / len(deltas):.3f}s "
                    f"(n={len(deltas)})"
                )
            try:
                from asyncio import get_event_loop

                trailing = get_event_loop().time() - self._last_notification_mono
                lines.append(f"# Trailing silence at end of capture: {trailing:.3f}s")
            except Exception:  # pragma: no cover - defensive
                pass
        else:
            lines.append("# Max notification size observed: n/a (no notifications)")
        if self.command_write:
            lines.append(f"# Command write at: {self.command_write['ts_iso']}")
        return lines

    def write_fixture(self, end_reason: str) -> str:
        os.makedirs(FIXTURE_DIR, exist_ok=True)
        path = fixture_path()
        lines: List[str] = []
        lines.append("# R3 HISTORY DOWNLOAD CAPTURE")
        lines.append(f"# Session: {session_id()}")
        lines.append("# Device address: passed via CLI (not recorded in fixture)")
        lines.append("# Command: FETCH_HISTORY 010500 written to COMMAND …0101 (response=True)")
        keep = (
            f"enabled ({self.keep_alive_interval}s)"
            if self.keep_alive_interval > 0
            else "disabled"
        )
        lines.append(f"# Keep-alive during download: {keep}")
        lines.append("")
        if self.gatt_lines:
            lines.extend(self.gatt_lines)
            lines.append("")
        if self.command_write:
            lines.append(
                f"# COMMAND WRITE: [{self.command_write['ts_iso']}] "
                f"{self.command_write['hex']}"
            )
            lines.append("")
        lines.append("--- NOTIFICATIONS ---")
        lines.append("")
        for n in self.notifications:
            ts = datetime.fromisoformat(n["ts_iso"])
            lines.append(hex_line(bytes.fromhex(n["hex"]), ts))
        lines.append("")
        lines.extend(self._summary_stats())
        lines.append(f"# Download ended by: {end_reason}")
        lines.append(
            f"# Phases completed: {'; '.join(self.phase_notes) if self.phase_notes else 'none'}"
        )
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        print(f"[+] Wrote fixture {path} ({len(self.notifications)} notifications)")
        return path

        print(f"[+] Wrote fixture {path} ({len(self.notifications)} notifications)")
        return path

    # ------------------------------------------------------------------ #
    # Top-level run
    # ------------------------------------------------------------------ #
    async def run(self) -> int:
        keeper = None
        poller = None
        try:
            await self.connect()
            await self.discover_services()
            ok = await self.authenticate()
            if not ok:
                print("[-] Authentication failed - aborting")
                return 1
            await self.subscribe()
            self.phase_notes.append("Subscribed to DATA notifications + COMMAND indications")
            # Per capture-analysis section 7: write 01 05 00 repeatedly
            # (every ~5 s, as the app does) to keep the history download
            # producing DATA notifications on a single connection.
            poller = asyncio.create_task(self._poll_history())
            if self.keep_alive_interval > 0:
                keeper = asyncio.create_task(self._keep_alive_loop())
            end_reason = await self.capture()
        finally:
            if poller is not None:
                poller.cancel()
                try:
                    await poller
                except asyncio.CancelledError:
                    pass
            if keeper is not None:
                keeper.cancel()
                try:
                    await keeper
                except asyncio.CancelledError:
                    pass
            await self.disconnect()
        self.write_fixture(end_reason)
        print("[+] R3 complete")
        return 0

    async def _poll_history(self) -> None:
        """Write 01 05 00 then 0x03 to COMMAND every ~5 s (capture-analysis:
        app polls with 01 05 00; post-reconnect it writes ACTIVATE 02 then 03)."""
        assert self.client is not None
        while True:
            await asyncio.sleep(5.0)
            if self._stop.is_set():
                return
            if not self.client or not self.client.is_connected:
                continue
            try:
                await self.client.write_gatt_char(
                    UUID_COMMAND, CMD_FETCH_HISTORY, response=True
                )
                print("[+] FETCH_HISTORY 01 05 00 re-sent (poll)")
                # Proven sequence from capture: ACTIVATE 02 then 03 on COMMAND.
                await asyncio.sleep(0.2)
                if self._stop.is_set():
                    return
                await self.client.write_gatt_char(
                    UUID_COMMAND, bytes([0x03]), response=True
                )
                print("[+] COMMAND 0x03 written (poll)")
            except Exception as exc:
                print(f"[-] History poll write failed: {exc}")
                return


async def main(
    address: str,
    seconds: float,
    silence_timeout: float,
    keep_alive_interval: float,
) -> int:
    recorder = HistoryRecorder(
        address,
        seconds,
        silence_timeout=silence_timeout,
        keep_alive_interval=keep_alive_interval,
    )
    return await recorder.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="R3: Capture Flow 2 history download after CMD_FETCH_HISTORY (010500)"
    )
    parser.add_argument("address", help="Flow 2 BLE device address")
    parser.add_argument(
        "seconds",
        nargs="?",
        type=float,
        default=CAPTURE_SECONDS_DEFAULT,
        help=f"Notification capture duration in seconds "
             f"(default: {CAPTURE_SECONDS_DEFAULT})",
    )
    parser.add_argument(
        "--silence-timeout",
        type=float,
        default=SILENCE_TIMEOUT_DEFAULT,
        help=f"Stop early after this many seconds with no notification "
             f"(default: {SILENCE_TIMEOUT_DEFAULT}; 0 disables early stop)",
    )
    parser.add_argument(
        "--keep-alive-interval",
        type=float,
        default=KEEP_ALIVE_INTERVAL_DEFAULT,
        help="Send ACTIVATE (0x02) to COMMAND every N seconds during the "
             "download (default: 0 = disabled). Use with caution.",
    )
    args = parser.parse_args()
    sys.exit(asyncio.run(main(
        args.address,
        args.seconds,
        args.silence_timeout,
        args.keep_alive_interval,
    )))

