#!/usr/bin/env python3
"""
Research probe R2 - verify the Flow 2 live-stream cycle on real hardware.

Implements the known-good sequence from docs/research/capture-analysis.md
section 8:

    1. Connect  ->  write AUTH_KEY to AUTH (...0201), response=True.
    2. Subscribe ->  enable DATA notifications (CCCD 0x0100 on ...0102).
    3. Trigger  ->  write 01 05 00 to COMMAND (...0101), response=True;
                    expect a DATA notification on ...0102 within ~1 s.
    4. Keep-alive ->  write ACTIVATE (0x02) to COMMAND every ~5 s,
                      response=False, for the whole capture window.
    5. Record every DATA notification (timestamp, size, hex); confirm the
       type byte is 0x01/0x02 at offset 0.

The probe runs the entire sequence unattended for its full duration, handles a
disconnect/reconnect automatically (re-auth + re-subscribe), and writes:

  * a human-readable log  tests/fixtures/live_probe_<session>.log
                          <- paste this back
  * the notification fixture tests/fixtures/live_<session>.hex
                          <- ground truth for the team

Usage (real hardware required; the address is passed via CLI, never hardcoded):

    python research/live_stream.py <device_address> [capture_seconds]

James's one-line run instruction:

    python research/live_stream.py <FLOW2_ADDRESS> 60

No manual hex writes, no Wireshark, and no output interpretation is needed
from the person running it - just a powered-on Flow 2 within range.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

# Allow `python research/live_stream.py` from any working directory.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from bleak import BleakClient  # noqa: E402
from bleak.backends.characteristic import BleakGATTCharacteristic  # noqa: E402

from src.flow_bt.constants import (  # noqa: E402
    AUTH_KEY,
    CMD_ACTIVATE,
    CMD_FETCH_HISTORY,
    UUID_AUTH,
    UUID_COMMAND,
    UUID_DATA,
)

FIXTURE_DIR = Path("tests/fixtures")
CONNECT_TIMEOUT = 20.0
KEEP_ALIVE_INTERVAL = 5.0
DATA_NOTIFY_TIMEOUT = 1.0
RECONNECT_ATTEMPTS = 3
RECONNECT_DELAY = 3.0

ACTIVATE = CMD_ACTIVATE           # 0x02 keep-alive
FETCH_HISTORY = CMD_FETCH_HISTORY  # 01 05 00 - live-stream trigger (section 8)
CCCD_NOTIFY = bytes([0x01, 0x00])
LIVE_TYPES = {0x01, 0x02}

logger = logging.getLogger("flow_bt.r2_probe")
Notification = tuple[str, int, str]  # (iso_ts, size, hex)
def session_id() -> str:
    """UTC timestamp used to name this probe session's outputs."""
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LiveStreamProbe:
    """Drive the R2 live-stream sequence on one (possibly re-connected) BLE link."""

    def __init__(self, address: str, seconds: float) -> None:
        self.address = address
        self.seconds = seconds
        self._loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
        self._queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._command_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._disconnected = asyncio.Event()

        self.notifications: list[Notification] = []
        self.command_writes: list[tuple[str, str]] = []
        self.events: list[str] = []
        self.phase_notes: list[str] = []
        self.reconnects = 0
        self.trigger_ok = False
        self.trigger_latency_ms: float | None = None
        self._stop = False

    # ------------------------------------------------------------------ #
    # Logging (console + in-memory event stream for the pasted log file)
    # ------------------------------------------------------------------ #
    def log(self, message: str) -> None:
        entry = f"[{iso_now()}] {message}"
        self.events.append(entry)
        logger.info(message)

    # ------------------------------------------------------------------ #
    # BLE lifecycle
    # ------------------------------------------------------------------ #
    async def _create_client(self) -> BleakClient:
        client = BleakClient(
            self.address,
            timeout=CONNECT_TIMEOUT,
            disconnected_callback=lambda _c: self._disconnected.set(),
        )
        await asyncio.wait_for(client.connect(), timeout=CONNECT_TIMEOUT)
        return client

    async def _discover_services(self, client: BleakClient) -> None:
        found: list[str] = []
        for service in client.services:
            for char in service.characteristics:
                cuuid = str(char.uuid)
                if cuuid in (str(UUID_AUTH), str(UUID_COMMAND), str(UUID_DATA)):
                    found.append(f"{cuuid}({','.join(char.properties)})")
        self.log(f"[+] Discovered relevant characteristics: {found}")
        self.phase_notes.append("Discovered AUTH/COMMAND/DATA by UUID")

    async def _authenticate(self, client: BleakClient) -> None:
        await asyncio.wait_for(
            client.write_gatt_char(UUID_AUTH, AUTH_KEY, response=True),
            timeout=CONNECT_TIMEOUT,
        )
        self.command_writes.append((iso_now(), AUTH_KEY.hex()))
        self.log("[+] AUTH_KEY written to AUTH (...0201), response=True")

    async def _subscribe(self, client: BleakClient) -> None:
        # start_notify writes CCCD 0x0100 to the DATA characteristic internally.
        await asyncio.wait_for(
            client.start_notify(UUID_DATA, self._on_notification),
            timeout=CONNECT_TIMEOUT,
        )
        self.phase_notes.append("Subscribed to DATA notifications (CCCD 0x0100)")
        self.log("[+] Subscribed to DATA notifications (...0102)")

    async def _subscribe_command(self, client: BleakClient) -> None:
        # Enable COMMAND indications (CCCD 0x0200) to receive the device's
        # unsolicited 05 XX 00 stream-start signal per capture-analysis §7.
        await asyncio.wait_for(
            client.start_notify(UUID_COMMAND, self._on_notification),
            timeout=CONNECT_TIMEOUT,
        )
        self.phase_notes.append("Subscribed to COMMAND indications (CCCD 0x0200)")
        self.log("[+] Subscribed to COMMAND indications (...0101)")

    def _on_notification(
        self, sender: BleakGATTCharacteristic, data: bytearray
    ) -> None:
        payload = bytes(data)
        self._loop.call_soon_threadsafe(self._queue.put_nowait, payload)
        # Route COMMAND characteristic indications to a separate queue so the
        # probe can detect the device's 05 XX 00 stream-start signal
        # (capture-analysis section 7).
        if str(sender.uuid) == str(UUID_COMMAND):
            self._loop.call_soon_threadsafe(
                self._command_queue.put_nowait, payload
            )

    async def _write_command(
        self, client: BleakClient, payload: bytes, label: str
    ) -> None:
        await asyncio.wait_for(
            client.write_gatt_char(UUID_COMMAND, payload, response=True),
            timeout=CONNECT_TIMEOUT,
        )
        self.command_writes.append((iso_now(), payload.hex()))
        self.log(f"[+] {label} written to COMMAND (...0101): {payload.hex()}")

    # ------------------------------------------------------------------ #
    # Capture on a single connection
    # ------------------------------------------------------------------ #
    async def _capture_once(self, client: BleakClient, end_time: float) -> None:
        """Subscribe -> wait for stream-start -> poll 01 05 00 -> keep-alive -> drain."""
        await self._subscribe(client)
        await self._subscribe_command(client)

        # Initial ACTIVATE (accepted as keep-alive, not the stream trigger).
        await self._write_command(
            client, ACTIVATE, "ACTIVATE (0x02) initial keep-alive"
        )

        # Wait for the device's unsolicited 05 XX 00 COMMAND indication
        # (stream-start signal, per capture-analysis section 7), then poll.
        try:
            cmd_data = await asyncio.wait_for(
                self._command_queue.get(), timeout=8.0
            )
            if cmd_data and cmd_data[:1] == bytes([0x05]):
                self.log(
                    f"[+] Stream-start indication on COMMAND: {cmd_data.hex(' ')}"
                )
                self.phase_notes.append(
                    f"Stream-start indication 05 XX 00 received ({cmd_data.hex(' ')})"
                )
        except asyncio.TimeoutError:
            self.log("[-] No stream-start indication within 8 s; polling anyway")
            self.phase_notes.append("No stream-start indication within 8 s")

        # Poll 01 05 00 once immediately, then periodically (~3 s).
        t0_poll = self._loop.time()
        await self._poll_once(client, t0_poll)

        keep_alive = asyncio.create_task(self._keep_alive(client, end_time))
        poller = asyncio.create_task(self._poller(client, end_time))
        try:
            # Drain notifications until the window ends or the link drops.
            while self._loop.time() < end_time and not self._disconnected.is_set():
                packet: bytes | None = None
                with contextlib.suppress(asyncio.TimeoutError):
                    packet = await asyncio.wait_for(self._queue.get(), timeout=0.5)
                if packet is None:
                    continue
                self._record(packet)
        finally:
            keep_alive.cancel()
            poller.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await keep_alive
            with contextlib.suppress(asyncio.CancelledError):
                await poller

        try:
            await client.stop_notify(UUID_DATA)
        except Exception as exc:
            self.log(f"[!] stop_notify raised: {exc!r}")
        try:
            await client.stop_notify(UUID_COMMAND)
        except Exception as exc:
            self.log(f"[!] stop_notify(COMMAND) raised: {exc!r}")

    async def _poll_once(self, client: BleakClient, t0_poll: float) -> None:
        """Write 01 05 00 once and record any DATA notification that follows."""
        await self._write_command(
            client, FETCH_HISTORY, "FETCH_HISTORY 01 05 00 (live-stream poll)"
        )
        try:
            data = await asyncio.wait_for(
                self._queue.get(), timeout=DATA_NOTIFY_TIMEOUT
            )
            latency = (self._loop.time() - t0_poll) * 1000.0
            if not self.trigger_ok:
                self.trigger_ok = True
                self.trigger_latency_ms = latency
            self._record(data)
            self.phase_notes.append(
                f"Poll OK: DATA notification after {latency:.0f} ms "
                f"({len(data)} bytes)"
            )
            self.log(
                f"[+] Poll OK: DATA notification after {latency:.0f} ms "
                f"({len(data)} bytes)"
            )
        except asyncio.TimeoutError:
            self.log("[-] Poll: no DATA notification within ~1 s")

    async def _poller(
        self, client: BleakClient, end_time: float
    ) -> None:
        """Poll 01 05 00 every ~3 s to keep the stream producing samples."""
        while self._loop.time() < end_time and not self._disconnected.is_set():
            try:
                await asyncio.wait_for(
                    self._disconnected.wait(), timeout=3.0
                )
            except asyncio.TimeoutError:
                pass
            if self._disconnected.is_set() or self._loop.time() >= end_time:
                break
            if client.is_connected:
                try:
                    await self._write_command(
                        client, FETCH_HISTORY, "FETCH_HISTORY 01 05 00 (poll)"
                    )
                except Exception as exc:
                    self.log(f"[!] poll write raised: {exc!r}")

    async def _keep_alive(self, client: BleakClient, end_time: float) -> None:
        while self._loop.time() < end_time and not self._disconnected.is_set():
            if client.is_connected:
                try:
                    await client.write_gatt_char(
                        UUID_COMMAND, ACTIVATE, response=False
                    )
                except Exception as exc:
                    self.log(f"[!] keep-alive write raised: {exc!r}")
                    break
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(
                    self._disconnected.wait(), timeout=KEEP_ALIVE_INTERVAL
                )

    def _record(self, data: bytes) -> None:
        self.notifications.append((iso_now(), len(data), data.hex(" ")))
        first = data[0] if data else None
        size_ok = len(data) in (3, 20)
        type_ok = first in LIVE_TYPES if first is not None else False
        self.log(
            f"[NOTIFY] size={len(data):02d} first_byte=0x{first:02x} "
            f"type_ok={type_ok} size_ok={size_ok} hex={data.hex(' ')}"
        )
    # ------------------------------------------------------------------ #
    # Top-level run with reconnect handling
    # ------------------------------------------------------------------ #
    async def run(self) -> int:
        end_time = self._loop.time() + self.seconds
        attempt = 0
        while self._loop.time() < end_time and not self._stop:
            attempt += 1
            self._disconnected.clear()
            self.log(f"[~] Connect attempt {attempt} -> {self.address}")
            client: BleakClient | None = None
            try:
                client = await self._create_client()
                await self._discover_services(client)
                await self._authenticate(client)
                self.phase_notes.append("Connected + AUTH_KEY accepted")
                await self._capture_once(client, end_time)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.log(f"[-] Attempt {attempt} error: {exc!r}")
            finally:
                if client is not None:
                    try:
                        await client.disconnect()
                    except Exception as exc:
                        self.log(f"[!] disconnect raised: {exc!r}")

            if self._loop.time() >= end_time:
                break
            if self._disconnected.is_set() and attempt < RECONNECT_ATTEMPTS:
                self.reconnects += 1
                self.log(
                    f"[!] Link dropped; reconnect #{self.reconnects} "
                    f"in {RECONNECT_DELAY}s"
                )
                await asyncio.sleep(RECONNECT_DELAY)
                continue
            break

        self._write_outputs()
        self._print_summary()
        return 0

    # ------------------------------------------------------------------ #
    # Outputs: log + fixture
    # ------------------------------------------------------------------ #
    def _write_outputs(self) -> None:
        FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
        session = session_id()
        log_path = FIXTURE_DIR / f"live_probe_{session}.log"
        hex_path = FIXTURE_DIR / f"live_{session}.hex"

        lines: list[str] = []
        lines.append("# Flow 2 R2 live-stream probe log")
        lines.append(f"# Session: {session}")
        lines.append("# Device address: passed via CLI (not recorded here)")
        lines.append(f"# Duration: {self.seconds}s")
        lines.append(f"# Start (UTC): {iso_now()}")
        lines.append("")
        lines.append("## Sequence (capture-analysis.md section 8)")
        lines.append("  1. Connect -> write AUTH_KEY to AUTH (...0201), response=True")
        lines.append("  2. Subscribe -> enable DATA notifications")
        lines.append("                  (CCCD 0x0100 on ...0102)")
        lines.append("  3. Trigger -> write 01 05 00 to COMMAND")
        lines.append("                  (...0101), response=True; expect DATA ~1 s")
        lines.append("                  expect DATA ~1 s")
        lines.append("  4. Keep-alive -> ACTIVATE (0x02) to COMMAND every ~5 s,")
        lines.append("                  response=False")
        lines.append("  5. Record every DATA notification (ts, size, hex);")
        lines.append("     confirm type byte 0x01/0x02 at offset 0")
        lines.append("")
        lines.append("## Events")
        for entry in self.events:
            lines.append(entry)
        lines.append("")
        lines.append("## Summary")
        lines.append(f"# Total notifications captured: {len(self.notifications)}")
        lines.append(f"# Reconnects: {self.reconnects}")
        lines.append(f"# Trigger (01 05 00) success: {self.trigger_ok}")
        if self.trigger_latency_ms is not None:
            lines.append(f"# Trigger latency: {self.trigger_latency_ms:.0f} ms")
        first_bytes = {n[2].split(" ")[0] for n in self.notifications}
        lines.append(f"# Notification first bytes observed: {sorted(first_bytes)}")
        sizes = {n[1] for n in self.notifications}
        lines.append(f"# Notification sizes observed: {sorted(sizes)}")
        phases = "; ".join(self.phase_notes) if self.phase_notes else "none"
        lines.append(f"# Phases completed: {phases}")
        lines.append("")
        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.log(f"[+] Wrote log {log_path}")

        # Fixture (committed ground-truth format, address not recorded).
        flines: list[str] = []
        flines.append("# R2 LIVE STREAM CAPTURE")
        flines.append(f"# Session: {session}")
        flines.append("# Device address: passed via CLI (not recorded in fixture)")
        flines.append("# Keep-alive ACTIVATE response mode: False (section 8 step 4)")
        flines.append("# Trigger: FETCH_HISTORY 01 05 00 to COMMAND")
        flines.append("(...0101), response=True")
        flines.append("")
        flines.append("## GATT SERVICES (discovered by UUID; handles are")
        flines.append("session-specific)")
        flines.append(
            f"  CHAR {UUID_DATA} properties=notify "
            f"svc=30390100-4e55-4c10-9dce-b654f35fdf99 (DATA)"
        )
        flines.append(
            f"  CHAR {UUID_COMMAND} properties=indicate,write "
            f"svc=30390100-4e55-4c10-9dce-b654f35fdf99 (COMMAND)"
        )
        flines.append(
            f"  CHAR {UUID_AUTH} properties=write,read "
            f"svc=30390200-4e55-4c10-9dce-b654f35fdf99 (AUTH)"
        )
        flines.append("")
        flines.append("## COMMAND WRITE: FETCH_HISTORY 01 05 00 (live-stream trigger)")
        flines.append("")
        flines.append("--- NOTIFICATIONS ---")
        for ts, size, hex_ in self.notifications:
            flines.append(f"[{ts}] {size:02d} {hex_}")
        flines.append("")
        flines.append(f"# Total notifications captured: {len(self.notifications)}")
        flines.append(f"# Phases completed: {phases}")
        hex_path.write_text("\n".join(flines) + "\n", encoding="utf-8")
        self.log(
            f"[+] Wrote fixture {hex_path} "
            f"({len(self.notifications)} notifications)"
        )

    def _print_summary(self) -> None:
        print("===== R2 live-stream probe summary =====")
        print(f"Notifications captured: {len(self.notifications)}")
        print(f"Trigger (01 05 00) success: {self.trigger_ok}")
        if self.trigger_latency_ms is not None:
            print(f"Trigger latency: {self.trigger_latency_ms:.0f} ms")
        print(f"Reconnects: {self.reconnects}")
        print("Paste tests/fixtures/live_probe_*.log back to the team.")


async def main(address: str, seconds: float) -> int:
    probe = LiveStreamProbe(address, seconds)
    return await probe.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="R2: Verify the Flow 2 live-stream cycle "
        "(capture-analysis.md section 8). "
        "Runs unattended; writes log + fixture to tests/fixtures/."
    )
    parser.add_argument("address", help="Flow 2 BLE device address (MAC)")
    parser.add_argument(
        "seconds",
        nargs="?",
        type=float,
        default=60.0,
        help="Capture duration in seconds (default: 60)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Console/log verbosity (default: INFO)",
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    sys.exit(asyncio.run(main(args.address, args.seconds)))
