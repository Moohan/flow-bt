#!/usr/bin/env python3
"""
Research script R12 Stage 3: fresh-sync replay probe against real hardware.

Per the r12_task.md dispatch (Stage 3), with the phone USB-connected and the
Plume app having just completed a fresh sync (phone Bluetooth then disabled so
the sensor is free), this PC connects to the Flow 2 and runs:

  connect -> subscribe DATA notify + COMMAND indicate ->
  read AUTH mailbox (8-byte value, LOGGED to gitignored capture only) ->
  write that exact value back to AUTH -> write 01 05 00 to COMMAND ->
  capture 90 s (variant B: ACTIVATE 0x02 written to COMMAND every 5 s) ->
  disconnect.

Purpose:
  * Reproduce the app's successful post-sync state from the PC side.
  * LOG the AUTH mailbox value (timestamp + hex, gitignored captures only) to
    decide R12 task (b): does the mailbox hold the last app-written (static)
    value (~0x81ce/0x821c from Nov 10) or a ticked/current value (~0x81a2,
    i.e. (unix - 1794310242) mod 65536 at probe time)?
  * If DATA notifications arrive: save fixture (no MAC) and declare auth
    solved (freshness window confirmed); run full C6 confirmation.

If silent even with a fresh same-day value: the device validates something
unforgeable beyond the mailbox counter — report that explicitly.

Run logs + the logged mailbox value go ONLY to research/captures/ (gitignored).
The device address is passed via --address; never recorded in a committed
fixture. Runtime console output never includes secret bytes.

Usage:
    python research/r12_fresh_sync_probe.py --address <addr>
        [--capture-seconds 90]
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bleak import BleakClient

from flow_bt.constants import (  # noqa: E402  (import after path insert)
    UUID_AUTH,
    UUID_COMMAND,
    UUID_DATA,
)

CAPTURE_SECONDS_DEFAULT = 90.0
CONNECT_TIMEOUT = 20.0
ACTIVATE_PERIOD_SECONDS = 5.0
LOG_DIR = Path("research/captures/r12_stage3")
FIXTURE_DIR = Path("tests/fixtures")

# Command under test: 01 05 00 (the fetch initiator recovered from the R10
# bugreport capture; NOT the bare 0x06 currently in constants.py).
FETCH_0105: bytes = bytes([0x01, 0x05, 0x00])
ACTIVATE: bytes = bytes([0x02])


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def hex_bytes(data: bytes) -> str:
    return data.hex(" ")


def characteristic_by_uuid(client: BleakClient, uuid: str):
    """Return the characteristic matching uuid, searching every service."""
    for service in client.services:
        for ch in service.characteristics:
            if str(ch.uuid).lower() == uuid.lower():
                return ch
    return None


class Capture:
    """Collects timestamped notifications/indications during one run."""

    def __init__(self, capture_seconds: float) -> None:
        self.capture_seconds = capture_seconds
        self.data_notifications: list[tuple[float, int, bytes]] = []
        self.command_indications: list[tuple[float, bytes]] = []
        self.events: list[str] = []
        self.mailbox_value: bytes | None = None
        self.mailbox_ts_iso: str | None = None

    def log(self, text: str) -> None:
        self.events.append(text)
        print(text, flush=True)

    def fixture_text(self, cmd_write_ts: float | None) -> str:
        """Render DATA notifications as a tests/fixtures/*.hex file (no MAC)."""
        lines: list[str] = [
            "# R12 fresh-sync replay probe (AUTH mailbox replay + 01 05 00)",
            "# Variant: B + ACTIVATE 02 every 5 s",
            "# Device address: not recorded (passed via CLI / captured anonymised)",
            "# No MAC addresses or secret values in this fixture.",
            "# Timestamps are capture-relative seconds from capture start.",
            "# Each DATA notification is the ATT value on handle 0x0028.",
            "# One notification per line: [timestamp] <size_decimal> <hex payload>",
            "",
            "  CHAR 30390101-4e55-4c10-9dce-b654f35fdf99 handle=COMMAND properties=indicate,write",
            "  CHAR 30390102-4e55-4c10-9dce-b654f35fdf99 handle=DATA properties=notify",
            "  CHAR 30390201-4e55-4c10-9dce-b654f35fdf99 handle=AUTH properties=write,read",
            "",
            "# AUTH mailbox value (fresh post-app-sync): logged to research/captures/r12_stage3/",
            "# not recorded here (per-session secret).",
            "# COMMAND WRITE: [capture-relative] 01 05 00",
        ]
        if cmd_write_ts is not None:
            lines.append(f"# COMMAND WRITE: [{cmd_write_ts:.6f}] 01 05 00")
        lines.append("")
        lines.append("--- NOTIFICATIONS ---")
        lines.append("")
        for ts, size, data in self.data_notifications:
            lines.append(f"[{ts:.6f}] {size} {data.hex(' ')}")
        lines.append("")
        lines.append(f"# Total notifications captured: {len(self.data_notifications)}")
        lines.append(f"# Total notification payload bytes: {sum(s for _, s, _ in self.data_notifications)}")
        lines.append("")
        return "\n".join(lines) + "\n"


async def run_probe(address: str, capture_seconds: float) -> Capture:
    """Run the fresh-sync replay probe; return its capture."""
    cap = Capture(capture_seconds)
    cap.log(f"=== R12 fresh-sync replay probe (variant B: ACTIVATE every {ACTIVATE_PERIOD_SECONDS}s) ===")
    cap.log(f"{now_iso()} connecting to {address}")
    client = BleakClient(address, timeout=CONNECT_TIMEOUT)
    cmd_write_monotonic: float | None = None
    try:
        await asyncio.wait_for(client.connect(), timeout=CONNECT_TIMEOUT)
        cap.log(f"{now_iso()} connected; services={len(client.services.services)}")

        data_ch = characteristic_by_uuid(client, UUID_DATA)
        cmd_ch = characteristic_by_uuid(client, UUID_COMMAND)
        auth_ch = characteristic_by_uuid(client, UUID_AUTH)
        if data_ch is None or cmd_ch is None or auth_ch is None:
            cap.log("ERROR: could not discover all required characteristics")
            return cap
        cap.log(
            f"DATA handle={data_ch.handle} COMMAND handle={cmd_ch.handle} "
            f"AUTH handle={auth_ch.handle}"
        )

        def on_data(sender, data: bytearray) -> None:
            b = bytes(data)
            cap.data_notifications.append((time.monotonic(), len(b), b))
            cap.log(f"EVENT DATA NTF size={len(b)} hex={hex_bytes(b)}")

        def on_command(sender, data: bytearray) -> None:
            b = bytes(data)
            cap.command_indications.append((time.monotonic(), b))
            cap.log(f"EVENT CMD IND size={len(b)} hex={hex_bytes(b)}")

        await client.start_notify(data_ch, on_data)
        await client.start_notify(cmd_ch, on_command)
        cap.log(f"{now_iso()} subscribed to DATA notify + COMMAND indicate")

        # Read the AUTH mailbox and log the exact value (gitignored capture only).
        try:
            cap.mailbox_ts_iso = now_iso()
            mailbox_value = await client.read_gatt_char(auth_ch)
            cap.mailbox_value = mailbox_value
            cap.log(
                f"{cap.mailbox_ts_iso} AUTH mailbox read: {len(mailbox_value)} bytes "
                f"(value logged to gitignored capture only - per-session secret)"
            )
            await client.write_gatt_char(auth_ch, mailbox_value, response=True)
            cap.log(
                f"{now_iso()} AUTH mailbox value written back ({len(mailbox_value)} bytes)"
            )
        except Exception as exc:  # noqa: BLE001 (research script; never abort)
            cap.log(f"ERROR: AUTH mailbox read/write failed: {type(exc).__name__}: {exc}")

        # Trigger history download with the real fetch command.
        await client.write_gatt_char(cmd_ch, FETCH_0105, response=True)
        cmd_write_monotonic = time.monotonic()
        cap.log(f"{now_iso()} 01 05 00 written to COMMAND")
        # Capture window with ACTIVATE keep-alive every 5 s.
        start = time.monotonic()
        next_activate = start + ACTIVATE_PERIOD_SECONDS
        while time.monotonic() - start < capture_seconds:
            if time.monotonic() >= next_activate:
                try:
                    await client.write_gatt_char(cmd_ch, ACTIVATE, response=True)
                    cap.log(f"ACTIVATE 02 written at t={time.monotonic() - start:.1f}s")
                except Exception as exc:  # noqa: BLE001 (keep capture alive)
                    cap.log(f"ACTIVATE failed: {exc}")
                next_activate += ACTIVATE_PERIOD_SECONDS
            await asyncio.sleep(0.2)

        cap.log(f"{now_iso()} capture window complete")
    except Exception as exc:  # noqa: BLE001 (research script; never abort)
        cap.log(f"ERROR: probe failed with {type(exc).__name__}: {exc}")
    finally:
        try:
            await asyncio.wait_for(client.disconnect(), timeout=20.0)
            cap.log(f"{now_iso()} disconnected")
        except Exception as exc:  # noqa: BLE001 (research script; never abort)
            cap.log(f"disconnect warning: {type(exc).__name__}: {exc}")

    # --- save run log (gitignored evidence) ---
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    log_path = LOG_DIR / f"r12_fresh_sync_probe_{stamp}.log"
    log_path.write_text("\n".join(cap.events) + "\n", encoding="utf-8")
    cap.log(f"Run log: {log_path}")

    # --- log the AUTH mailbox value + timestamp (gitignored, resolves task b) ---
    if cap.mailbox_value is not None:
        mb_path = LOG_DIR / f"auth_mailbox_{stamp}.txt"
        mb_path.write_text(
            f"timestamp_utc={cap.mailbox_ts_iso}\n"
            f"mailbox_hex={cap.mailbox_value.hex(' ')}\n"
            f"mailbox_bytes0-1={int.from_bytes(cap.mailbox_value[0:2], 'little')}\n"
            f"address={address}\n",
            encoding="utf-8",
        )
        cap.log(f"Auth mailbox value logged (gitignored): {mb_path}")

    # --- save DATA fixture (no MAC inside) if any DATA notifications arrived ---
    if cap.data_notifications:
        FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
        fixture_path = FIXTURE_DIR / f"r12_fresh_sync_variantB_{stamp}.hex"
        t0 = cap.data_notifications[0][0]
        rel_notifications = [
            (t - t0, size, data) for t, size, data in cap.data_notifications
        ]
        saved = cap.data_notifications
        cap.data_notifications = rel_notifications  # type: ignore[assignment]
        fixture_text = cap.fixture_text(cmd_write_monotonic)
        cap.data_notifications = saved
        fixture_path.write_text(fixture_text, encoding="utf-8")
        cap.log(f"Fixture: {fixture_path} ({len(rel_notifications)} DATA notification(s))")
    else:
        cap.log("Variant B: no DATA notifications; no fixture saved.")

    return cap


async def main() -> int:
    parser = argparse.ArgumentParser(
        description="R12 fresh-sync replay probe: AUTH mailbox replay + 01 05 00.\n"
        "Sequence: connect -> subscribe -> read/log AUTH mailbox -> replay exact "
        "value -> write 01 05 00 -> capture 90 s (ACTIVATE 02 every 5 s).",
    )
    parser.add_argument("--address", required=True, help="Flow 2 BLE device address")
    parser.add_argument(
        "--capture-seconds",
        type=float,
        default=CAPTURE_SECONDS_DEFAULT,
        help=f"Notification capture duration in seconds (default: {CAPTURE_SECONDS_DEFAULT})",
    )
    args = parser.parse_args()

    cap = await run_probe(args.address, args.capture_seconds)

    print("=== RESULT ===")
    print(
        f"Variant B (mailbox replay + 01 05 00, ACTIVATE 02 every 5 s): "
        f"{len(cap.data_notifications)} DATA notification(s), "
        f"{len(cap.command_indications)} COMMAND indication(s)"
    )
    if cap.data_notifications:
        print(
            "CONCLUSION: fresh AUTH mailbox replay + 01 05 00 produced history "
            "DATA notifications on this hardware — fixture saved; auth "
            "freshness window confirmed."
        )
    else:
        print(
            "CONCLUSION: fresh AUTH mailbox replay + 01 05 00 did NOT produce "
            "DATA notifications — device validates something unforgeable "
            "beyond the mailbox counter (or requires the app's 02/03 preamble "
            "seen in the R10 capture: AUTH -> 02 -> 03 -> 01 05 00)."
        )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
# END