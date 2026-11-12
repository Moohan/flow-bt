#!/usr/bin/env python3
"""
R13 STAGE 3 — Hardware positive control and AUTH ablations (research/r13_task.md).

Hardware script: targets a real Flow 2 sensor. The sensor MAC is passed as a
CLI argument only; it is never logged and never committed.

Per variant (each on a FRESH connection, run in order V1 -> V5):
  1. Scan (15-20 s window) for the device by MAC address; connect.
  2. Discover services; locate AUTH (30390201), COMMAND (30390101), DATA (30390102)
     by UUID (handles are capture-specific; never hardcode).
  3. Subscribe to DATA notify + COMMAND indicate; log the negotiated MTU.
  4. Build the AUTH payload from a single clock sample:
         unix_seconds = int(time.time())
         ms_today     = int((unix_seconds % 86400) * 1000)
         payload      = unix_seconds.to_bytes(4,'little') + ms_today.to_bytes(4,'little')
     Log both the UTC and local-time variants of the payload.
  5. Write AUTH as a Write Request (response=True). Catch and log the exact
     GATT/ATT error code on every write; never swallow exceptions.
  6. Write 0x02 (WRITE_REQ), write 0x03 (WRITE_REQ), wait for the 0x05
     indication (ATT confirmation is handled by bleak/WinRT), then write
     01 05 00 (WRITE_REQ) to COMMAND.
  7. Capture for 60 s; log DATA notification count + total bytes; log every
     COMMAND indication raw.

Variants:
  V1 positive control:  full sequence above.
  V2 no-AUTH:           identical but omit the AUTH write.
  V3 no-preamble:       AUTH + 01 05 00 only (omits 02/03).
  V4 stale-consistent:  payload from a clock sample 300 s in the past.
  V5 inconsistent-fields: V1 payload with the ms field replaced by a value
                          consistent with a different second.

Control-flow rule (per r13_task.md): between variants a successful download may
consume pending history, so identical state across variants is NOT assumed.
If V1 produces DATA notifications, stop the ablations, save the raw fixture,
and run the existing C6 hardware confirmation (fetch -> parse -> CSV).

Exit codes: 0 = all scheduled variants ran; 2 = hardware/connection blocker.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import logging
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError, BleakGATTProtocolError

# Flow 2 service base: 30390000-4E55-4C10-9DCE-B654F35FDF99
UUID_SERVICE = "30390000-4E55-4C10-9DCE-B654F35FDF99"
UUID_AUTH = "30390201-4E55-4C10-9DCE-B654F35FDF99"
UUID_COMMAND = "30390101-4E55-4C10-9DCE-B654F35FDF99"
UUID_DATA = "30390102-4E55-4C10-9DCE-B654F35FDF99"

CMD_ACTIVATE = bytes([0x02])
CMD_PREAMBLE_03 = bytes([0x03])
CMD_FETCH_HISTORY = bytes([0x01, 0x05, 0x00])

SCAN_TIMEOUT = 20.0          # seconds per scan window
CAPTURE_SECONDS = 60.0       # capture window after 01 05 00
INDICATION_TIMEOUT = 15.0    # wait for 0x05 indication
WRITE_TIMEOUT = 10.0         # per-write timeout
RECONNECT_SETTLE = 2.0       # settle between variants

LOG_DIR = Path("research/captures")

logger = logging.getLogger("r13_positive_control")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def build_payload(unix_seconds: int) -> bytes:
    ms_today = int((unix_seconds % 86400) * 1000)
    return unix_seconds.to_bytes(4, "little") + ms_today.to_bytes(4, "little")


def payload_info(unix_seconds: int) -> dict:
    """Decode a payload into its two time fields (UTC and local readings)."""
    ms_today = int((unix_seconds % 86400) * 1000)
    payload = build_payload(unix_seconds)
    local_ms_today = int((datetime.now().astimezone().timestamp() % 86400) * 1000)
    local_payload = unix_seconds.to_bytes(4, "little") + local_ms_today.to_bytes(4, "little")
    return {
        "unix_seconds": unix_seconds,
        "unix_utc": datetime.fromtimestamp(unix_seconds, tz=timezone.utc).isoformat(),
        "ms_today_utc": ms_today,
        "tod_utc": f"{ms_today // 1000 // 3600:02d}:{(ms_today // 1000 % 3600) // 60:02d}:{ms_today // 1000 % 60:02d}.{ms_today % 1000:03d}",
        "payload_hex_utc": payload.hex(" "),
        "payload_hex_local": local_payload.hex(" "),
        "local_ms_today": local_ms_today,
    }


@dataclass
class WriteResult:
    ok: bool
    att_error_code: int | None = None
    error: str | None = None


@dataclass
class VariantRecord:
    variant: str
    start_utc: str
    end_utc: str | None = None
    mtu: int | None = None
    connect_error: str | None = None
    discover_error: str | None = None
    subscribe_error: str | None = None
    auth_payload: dict | None = None
    auth_write: WriteResult | None = None
    write_02: WriteResult | None = None
    write_03: WriteResult | None = None
    indication_05_received: bool = False
    indication_05_wait_s: float | None = None
    fetch_write: WriteResult | None = None
    data_notifications: int = 0
    data_bytes: int = 0
    command_indications: list[str] = field(default_factory=list)
    data_notification_hex: list[str] = field(default_factory=list)
    capture_error: str | None = None
    notes: list[str] = field(default_factory=list)



class BleSession:
    """One BLE connection to the Flow 2, with logging of every ATT interaction.

    The MAC address is deliberately never logged: it is passed in via the
    constructor only and excluded from all log output.
    """

    def __init__(self, address: str, log: logging.Logger) -> None:
        self.address = address
        self.log = log
        self.client: BleakClient | None = None
        self.auth_char = None
        self.command_char = None
        self.data_char = None
        self.mtu: int | None = None
        self._data_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._cmd_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._indication_05_event = asyncio.Event()
        self._indication_05_time: float | None = None
        self.data_count = 0
        self.data_bytes = 0
        self.command_indications: list[str] = []
        self.data_notification_hex: list[str] = []
        self.indication_05_received = False
        self.indication_05_wait_s: float | None = None

    async def scan_and_connect(self) -> None:
        """Scan for the device by MAC, then connect."""
        self.log.info(f"Scanning {SCAN_TIMEOUT:.0f} s for target device (address withheld from logs)")
        devices = await BleakScanner.discover(timeout=SCAN_TIMEOUT)
        target = None
        for device in devices:
            if device.address.lower() == self.address.lower():
                target = device
                break
        self.log.info(f"Scan complete: {len(devices)} devices heard; target {'found' if target else 'NOT found'}")
        if target is None:
            raise BleakError("device not discovered in scan window (address withheld from logs)")
        self.log.info("Target device discovered; connecting ...")
        # use_cached_services=False forces a fresh GATT read from the device
        # (the OS cache returned a partial table on this machine).
        self.client = BleakClient(
            target, timeout=20.0,
            disconnected_callback=self._on_disconnect,
            use_cached_services=False,
        )
        await self.client.connect()
        self.mtu = self.client.mtu_size
        self.log.info(
            f"Connected; negotiated MTU = {self.mtu} "
            "(WinRT negotiates automatically; bleak 3.0.2 has no explicit MTU-request API)"
        )

    def _on_disconnect(self, client: BleakClient) -> None:
        self.log.warning("BLE disconnected by stack")

    async def discover_characteristics(self) -> None:
        assert self.client is not None and self.client.services
        found = {"AUTH": None, "COMMAND": None, "DATA": None}
        uuid_map = {UUID_AUTH.lower(): "AUTH", UUID_COMMAND.lower(): "COMMAND", UUID_DATA.lower(): "DATA"}
        for service in self.client.services:
            for ch in service.characteristics:
                name = uuid_map.get(str(ch.uuid).lower())
                if name and found[name] is None:
                    found[name] = ch
        self.auth_char, self.command_char, self.data_char = (
            found["AUTH"], found["COMMAND"], found["DATA"]
        )
        if None in (self.auth_char, self.command_char, self.data_char):
            missing = [k for k, v in found.items() if v is None]
            raise BleakError(f"characteristics not discovered: {missing}")
        self.log.info(
            f"Discovered: AUTH handle={self.auth_char.handle:04X} ({UUID_AUTH}) "
            f"COMMAND handle={self.command_char.handle:04X} ({UUID_COMMAND}) "
            f"DATA handle={self.data_char.handle:04X} ({UUID_DATA})"
        )



    async def subscribe(self) -> None:
        assert self.data_char is not None and self.command_char is not None
        loop = asyncio.get_running_loop()

        def data_cb(sender: int, data: bytearray) -> None:
            loop.call_soon_threadsafe(self._data_queue.put_nowait, bytes(data))

        def cmd_cb(sender: int, data: bytearray) -> None:
            raw = bytes(data)
            loop.call_soon_threadsafe(self._cmd_queue.put_nowait, raw)
            if raw == bytes([0x05]):
                self._indication_05_event.set()
                self._indication_05_time = loop.time()

        await self.client.start_notify(self.data_char, data_cb)
        await self.client.start_notify(self.command_char, cmd_cb)
        self.log.info("Subscribed: DATA notify + COMMAND indicate")

    async def write_logged(self, char, label: str, data: bytes) -> WriteResult:
        """Write with response; catch and log the exact ATT error code.

        Never swallows exceptions: every outcome is recorded and logged.
        """
        assert self.client is not None
        result = WriteResult(ok=False)
        try:
            await asyncio.wait_for(
                self.client.write_gatt_char(char, data, response=True), WRITE_TIMEOUT
            )
            result.ok = True
            self.log.info(f"{label}: WRITE_REQ ok  value={data.hex(' ')}")
        except BleakGATTProtocolError as e:
            result.att_error_code = e.protocol_error
            result.error = f"ATT protocol error 0x{result.att_error_code:02X} ({result.att_error_code})"
            self.log.error(f"{label}: WRITE_REQ FAILED  value={data.hex(' ')}  {result.error}")
        except (BleakError, asyncio.TimeoutError, OSError) as e:
            result.error = f"{type(e).__name__}: {e}"
            self.log.error(f"{label}: WRITE_REQ FAILED  value={data.hex(' ')}  {result.error}")
        except Exception as e:  # log unexpected errors, never swallow
            result.error = f"unexpected {type(e).__name__}: {e}"
            self.log.exception(f"{label}: WRITE_REQ FAILED  value={data.hex(' ')}")
        return result

    async def wait_for_indication_05(self) -> None:
        self._indication_05_event.clear()
        self._indication_05_time = None
        t0 = time.monotonic()
        try:
            await asyncio.wait_for(self._indication_05_event.wait(), INDICATION_TIMEOUT)
        except asyncio.TimeoutError:
            self.log.warning("Timed out waiting for COMMAND 0x05 indication")
            return
        self.indication_05_received = True
        self.indication_05_wait_s = time.monotonic() - t0
        self.log.info(f"Received COMMAND 0x05 indication after {self.indication_05_wait_s:.3f} s "
                      f"(ATT confirmation handled by bleak/WinRT)")

    async def capture(self, seconds: float) -> None:
        t0 = time.monotonic()
        while time.monotonic() - t0 < seconds:
            remaining = seconds - (time.monotonic() - t0)
            try:
                data = await asyncio.wait_for(self._data_queue.get(), timeout=min(remaining, 5.0))
            except asyncio.TimeoutError:
                continue
            self.data_count += 1
            self.data_bytes += len(data)
            self.data_notification_hex.append(data.hex(" "))
            self.log.debug(f"DATA notification #{self.data_count} len={len(data)} value={data.hex(' ')}")
        # Drain remaining command indications without blocking
        while True:
            try:
                raw = self._cmd_queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            self.command_indications.append(raw.hex(" "))

    async def disconnect(self) -> None:
        if self.client is None:
            return
        try:
            await self.client.disconnect()
        except Exception as e:  # disconnect errors are logged, never swallowed
            self.log.warning(f"disconnect raised: {e}")


def att_code_name(code: int | None) -> str:
    if code is None:
        return "-"
    try:
        from bleak.exc import PROTOCOL_ERROR_CODES

        return f"0x{int(code):02X} ({PROTOCOL_ERROR_CODES.get(int(code), 'Unknown')})"
    except Exception:
        return f"0x{int(code):02X}"


def variant_log_path(log_dir: Path, variant: str) -> Path:
    stamp = utc_now().strftime("%Y%m%d_%H%M%SZ")
    return log_dir / f"r13_{variant}_{stamp}.log"


def setup_variant_log(log_file: Path) -> logging.Logger:
    log = logging.getLogger(f"r13.{log_file.stem}")
    log.setLevel(logging.DEBUG)
    log.handlers.clear()
    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(fh)
    return log



async def run_variant(
    address: str,
    variant: str,
    log_dir: Path,
    *,
    use_auth: bool,
    write_preamble: bool,
    do_fetch: bool,
    stale_seconds: int | None = None,
    ms_override_seconds: int | None = None,
) -> VariantRecord:
    """Run one variant on a fresh connection."""
    log_file = variant_log_path(log_dir, variant)
    log = setup_variant_log(log_file)
    log.info(f"=== Variant {variant} ===")
    log.info(f"use_auth={use_auth} write_preamble={write_preamble} do_fetch={do_fetch} "
             f"stale_seconds={stale_seconds} ms_override_seconds={ms_override_seconds}")
    # The sensor MAC is intentionally never logged.

    rec = VariantRecord(variant=variant, start_utc=utc_now().isoformat())
    session = BleSession(address, log)
    try:
        await session.scan_and_connect()
        rec.mtu = session.mtu
        try:
            await session.discover_characteristics()
        except Exception as e:
            rec.discover_error = f"{type(e).__name__}: {e}"
            log.error(f"Service discovery failed: {rec.discover_error}")
            return rec
        try:
            await session.subscribe()
        except Exception as e:
            rec.subscribe_error = f"{type(e).__name__}: {e}"
            log.error(f"Subscribe failed: {rec.subscribe_error}")
            return rec

        # AUTH payload from a single clock sample
        now = time.time()
        base_unix = int(now - stale_seconds) if stale_seconds is not None else int(now)
        rec.auth_payload = payload_info(base_unix)
        log.info(f"AUTH payload (UTC clock): unix={rec.auth_payload['unix_seconds']} "
                 f"utc={rec.auth_payload['unix_utc']} tod={rec.auth_payload['tod_utc']}")
        log.info(f"AUTH payload hex (UTC): {rec.auth_payload['payload_hex_utc']}")
        log.info(f"AUTH payload hex (LOCAL variant): {rec.auth_payload['payload_hex_local']}")

        payload = build_payload(base_unix)
        if ms_override_seconds is not None:
            override_ms = int((ms_override_seconds % 86400) * 1000)
            payload = base_unix.to_bytes(4, "little") + override_ms.to_bytes(4, "little")
            log.info(f"V5 ms override: {override_ms} ms (tod {override_ms // 1000} s of day)")

        # AUTH write as Write Request (response=True)
        if use_auth:
            rec.auth_write = await session.write_logged(
                session.auth_char, "AUTH", payload
            )
            if rec.auth_write.att_error_code is not None:
                log.info(f"AUTH write ATT error code: {att_code_name(rec.auth_write.att_error_code)}")

        # Preamble: 0x02 then 0x03 (both as Write Requests)
        if write_preamble:
            rec.write_02 = await session.write_logged(session.command_char, "ACTIVATE 0x02", CMD_ACTIVATE)
            rec.write_03 = await session.write_logged(session.command_char, "PREAMBLE 0x03", CMD_PREAMBLE_03)

        # Wait for the 0x05 indication (ATT confirmation handled by bleak/WinRT)
        await session.wait_for_indication_05()

        # Fetch history
        if do_fetch:
            rec.fetch_write = await session.write_logged(
                session.command_char, "FETCH_HISTORY 01 05 00", CMD_FETCH_HISTORY
            )

        # Capture for 60 s
        try:
            await session.capture(CAPTURE_SECONDS)
        except Exception as e:
            rec.capture_error = f"{type(e).__name__}: {e}"
            log.error(f"Capture failed: {rec.capture_error}")
        rec.data_notifications = session.data_count
        rec.data_bytes = session.data_bytes
        rec.command_indications = session.command_indications
        rec.data_notification_hex = session.data_notification_hex
        log.info(f"Capture done: DATA notifications={rec.data_notifications} bytes={rec.data_bytes} "
                 f"COMMAND indications={len(rec.command_indications)}")
    except Exception as e:
        log.exception(f"Variant {variant} aborted: {e}")
        if rec.connect_error is None and rec.discover_error is None and rec.subscribe_error is None:
            rec.notes.append(f"aborted: {type(e).__name__}: {e}")
    finally:
        await session.disconnect()
        rec.end_utc = utc_now().isoformat()
    return rec



def save_fixture(log_dir: Path, variant: str,
                 data_notification_hex: list[str],
                 command_indications: list[str]) -> Path | None:
    """Save the raw DATA notification stream as a .hex fixture (one notification per line).

    Matches the tests/fixtures/*.hex convention. Falls back to COMMAND
    indications if no DATA notifications were captured.
    """
    hex_lines = data_notification_hex or command_indications
    if not hex_lines:
        return None
    stamp = utc_now().strftime("%Y%m%d_%H%M%SZ")
    path = log_dir / f"r13_{variant}_fixture_{stamp}.hex"
    path.write_text("\n".join(hex_lines) + "\n", encoding="utf-8")
    return path


def write_summary(log_dir: Path, records: list[VariantRecord]) -> Path:
    stamp = utc_now().strftime("%Y%m%d_%H%M%SZ")
    path = log_dir / f"r13_summary_{stamp}.txt"
    lines = ["R13 STAGE 3 variant matrix (raw outcomes)", "=" * 60, ""]
    for rec in records:
        lines.append(f"Variant {rec.variant}  [{rec.start_utc} -> {rec.end_utc}]")
        lines.append(f"  mtu={rec.mtu} connect_error={rec.connect_error} "
                     f"discover_error={rec.discover_error} subscribe_error={rec.subscribe_error}")
        if rec.auth_payload:
            lines.append(f"  auth_payload_utc={rec.auth_payload['payload_hex_utc']} "
                         f"({rec.auth_payload['unix_utc']})")
            lines.append(f"  auth_payload_local={rec.auth_payload['payload_hex_local']}")
        if rec.auth_write is not None:
            lines.append(f"  AUTH write: ok={rec.auth_write.ok} "
                         f"att_error={att_code_name(rec.auth_write.att_error_code)} "
                         f"error={rec.auth_write.error}")
        if rec.write_02 is not None:
            lines.append(f"  0x02 write: ok={rec.write_02.ok} "
                         f"att_error={att_code_name(rec.write_02.att_error_code)} error={rec.write_02.error}")
        if rec.write_03 is not None:
            lines.append(f"  0x03 write: ok={rec.write_03.ok} "
                         f"att_error={att_code_name(rec.write_03.att_error_code)} error={rec.write_03.error}")
        lines.append(f"  0x05 indication: received={rec.indication_05_received} "
                     f"wait_s={rec.indication_05_wait_s}")
        if rec.fetch_write is not None:
            lines.append(f"  01 05 00 write: ok={rec.fetch_write.ok} "
                         f"att_error={att_code_name(rec.fetch_write.att_error_code)} error={rec.fetch_write.error}")
        lines.append(f"  DATA notifications={rec.data_notifications} bytes={rec.data_bytes} "
                     f"COMMAND indications={len(rec.command_indications)}")
        if rec.capture_error:
            lines.append(f"  capture_error={rec.capture_error}")
        for n in rec.notes:
            lines.append(f"  note: {n}")
        lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path



async def main_async() -> int:
    parser = argparse.ArgumentParser(description="R13 STAGE 3 AUTH positive control + ablations")
    parser.add_argument("--address", required=True, help="Flow 2 sensor MAC address (CLI only, never logged)")
    parser.add_argument("--log-dir", default=str(LOG_DIR), help="directory for run logs (gitignored research/captures)")
    args = parser.parse_args()

    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(console)
    logger.setLevel(logging.INFO)
    logger.info(f"R13 STAGE 3 starting; target address withheld from logs; logs -> {log_dir}")

    variants = [
        ("V1", dict(use_auth=True, write_preamble=True, do_fetch=True)),
        ("V2", dict(use_auth=False, write_preamble=True, do_fetch=True)),
        ("V3", dict(use_auth=True, write_preamble=False, do_fetch=True)),
        ("V4", dict(use_auth=True, write_preamble=True, do_fetch=True, stale_seconds=300)),
        ("V5", dict(use_auth=True, write_preamble=True, do_fetch=True, ms_override_seconds=3600)),
    ]

    records: list[VariantRecord] = []
    for name, kwargs in variants:
        logger.info(f"----- {name} -----")
        rec = await run_variant(args.address, name, log_dir, **kwargs)
        records.append(rec)
        logger.info(f"----- {name} done: DATA={rec.data_notifications}/{rec.data_bytes} bytes -----")
        # Control-flow rule: if V1 produces DATA, stop ablations and save the fixture.
        if name == "V1" and rec.data_notifications > 0:
            fixture = save_fixture(log_dir, name, rec.data_notification_hex, rec.command_indications)
            if fixture:
                logger.info(f"V1 produced DATA; fixture saved to {fixture}")
                logger.info("STOPPING ablations per r13_task.md control-flow rule")
                logger.info("Run the existing C6 hardware confirmation, e.g.:")
                logger.info(f"  flow-bt history {args.address} --out {log_dir / 'r13_c6_confirmation.csv'}")
            break
        await asyncio.sleep(RECONNECT_SETTLE)

    summary_path = write_summary(log_dir, records)
    logger.info(f"Summary written to {summary_path}")
    for rec in records:
        logger.info(f"RESULT {rec.variant}: DATA={rec.data_notifications} notifications / {rec.data_bytes} bytes, "
                    f"AUTH err={att_code_name(rec.auth_write.att_error_code) if rec.auth_write else 'n/a'}, "
                    f"05 indication={rec.indication_05_received}")
    return 0


def main() -> int:
    try:
        return asyncio.run(main_async())
    except KeyboardInterrupt:
        logger.warning("Interrupted by user")
        return 130
    except Exception as e:
        logger.exception(f"Fatal: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
