#!/usr/bin/env python3
"""
Research script R11: decisive probe — fresh AUTH mailbox replay + 01 05 00.

Per variant, against real hardware (this PC's Bluetooth dongle; the Flow 2
sensor connectable; phone Bluetooth OFF — James confirmed):

  connect -> subscribe DATA notify + COMMAND indicate ->
  read AUTH mailbox (exact 8-byte value) -> write that exact value back to
  AUTH -> write 01 05 00 to COMMAND -> capture 90 s, logging every
  notification (timestamp, size, hex) -> disconnect.

Variant A: plain capture (no keep-alive).
Variant B: same, but ACTIVATE 0x02 written to COMMAND every 5 s during the
capture (mirrors the Plume app behaviour during a history download).

This combination (fresh mailbox replay + 01 05 00) has never been tested:
prior replays used the static AUTH_KEY or no auth, and all prior 01 05 00
hardware probes used static AUTH_KEY or no auth with a bare 0x06/01 05 00
that produced 0 DATA notifications (see research/captures/fetch_0105_probe_*.log).

If DATA notifications arrive, they are saved as a fixture in tests/fixtures/
(no MAC inside) — this would unblock the history-download path for this PC.
Run logs go ONLY to research/captures/ (gitignored). The device address is
passed via --address or discovered by scanning; it is never recorded in a
committed fixture. Runtime console output never includes secret bytes.

Usage:
    python research/r11_mailbox_0105_probe.py [--address <addr>]
        [--capture-seconds 90]
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bleak import BleakScanner, BleakClient

from flow_bt.constants import (  # noqa: E402  (import after path insert)
    UUID_AUTH,
    UUID_COMMAND,
    UUID_DATA,
)

FLOW_SERVICE_BASE = "30390000-4E55-4C10-9DCE-B654F35FDF99"
CAPTURE_SECONDS_DEFAULT = 90.0
CONNECT_TIMEOUT = 20.0
ACTIVATE_PERIOD_SECONDS = 5.0
INTER_VARIANT_GAP_SECONDS = 2.0
LOG_DIR = Path("research/captures")
FIXTURE_DIR = Path("tests/fixtures")

# Command under test: 01 05 00 (the fetch initiator recovered from the R10
# bugreport capture; NOT the bare 0x06 currently in constants.py).
FETCH_0105: bytes = bytes([0x01, 0x05, 0x00])
ACTIVATE: bytes = bytes([0x02])


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def session_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")


def hex_bytes(data: bytes) -> str:
    return data.hex(" ")


async def find_flow_device() -> object | None:
    """Scan for the Flow 2 (advertises the custom service or a FLOW- name)."""
    print(f"Scanning 8 seconds for Flow 2 ...")
    pairs = await BleakScanner.discover(timeout=8.0, return_adv=True)
    for d, adv in pairs.values():
        uuids = [str(u).lower() for u in (adv.service_uuids or [])]
        name = d.name or ""
        if FLOW_SERVICE_BASE.lower() in uuids or "FLOW" in name.upper():
            return d
    for d, adv in pairs.values():
        if d.name and "FLOW" in d.name.upper():
            return d
    return None


def characteristic_by_uuid(client: BleakClient, uuid: str):
    """Return the characteristic matching uuid, searching every service."""
    for service in client.services:
        for ch in service.characteristics:
            if str(ch.uuid).lower() == uuid.lower():
                return ch
    return None


class Capture:
    """Collects timestamped notifications/indications during one run."""

    def __init__(self, variant: str, use_activate: bool, capture_seconds: float) -> None:
        self.variant = variant
        self.use_activate = use_activate
        self.capture_seconds = capture_seconds
        self.data_notifications: list[tuple[float, int, bytes]] = []
        self.command_indications: list[tuple[float, bytes]] = []
        self.events: list[str] = []

    def log(self, text: str) -> None:
        self.events.append(text)
        print(text, flush=True)

    def fixture_text(
        self,
        cmd_write_ts: float | None,
        gatt_lines: list[str],
    ) -> str:
        """Render DATA notifications as a tests/fixtures/*.hex file (no MAC)."""
        lines: list[str] = [
            "# R11 mailbox-replay + 01 05 00 history probe",
            f"# Variant: {self.variant}" + (" + ACTIVATE 02 every 5 s" if self.use_activate else ""),
            "# Device address: not recorded (passed via CLI / captured anonymised)",
            "# No MAC addresses or secret values in this fixture.",
            "# Timestamps are capture-relative seconds from capture start.",
            "# Each DATA notification is the ATT value on handle 0x0028.",
            "# One notification per line: [timestamp] <size_decimal> <hex payload>",
            "",
        ]
        lines.extend(gatt_lines)
        lines.append("")
        lines.append("# COMMAND WRITE: [capture-relative] 01 05 00")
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
import time


async def run_variant(
    variant: str,
    address: str,
    capture_seconds: float,
    use_activate: bool,
) -> Capture:
    """Run one probe variant against the device; return its capture."""
    cap = Capture(variant, use_activate, capture_seconds)
    cap.log(f"=== Variant {variant}: {'ACTIVATE every 5s' if use_activate else 'no keep-alive'} ===")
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

        # Read the AUTH mailbox and replay the exact value back.
        mailbox_value: bytes | None = None
        try:
            mailbox_value = await client.read_gatt_char(auth_ch)
            cap.log(
                f"{now_iso()} AUTH mailbox read: {len(mailbox_value)} bytes "
                f"(value not logged - per-session secret)"
            )
            await client.write_gatt_char(auth_ch, mailbox_value, response=True)
            cap.log(
                f"{now_iso()} AUTH mailbox value written back ({len(mailbox_value)} bytes)"
            )
        except Exception as exc:  # noqa: BLE001 (research script; never abort variant)
            cap.log(f"ERROR: AUTH mailbox read/write failed: {type(exc).__name__}: {exc}")

        # Trigger history download with the real fetch command.
        await client.write_gatt_char(cmd_ch, FETCH_0105, response=True)
        cmd_write_monotonic = time.monotonic()
        cap.log(f"{now_iso()} 01 05 00 written to COMMAND")

        # Capture window.
        start = time.monotonic()
        next_activate = start + ACTIVATE_PERIOD_SECONDS
        while time.monotonic() - start < capture_seconds:
            if use_activate and time.monotonic() >= next_activate:
                try:
                    await client.write_gatt_char(cmd_ch, ACTIVATE, response=True)
                    cap.log(f"ACTIVATE 02 written at t={time.monotonic() - start:.1f}s")
                except Exception as exc:  # noqa: BLE001 (keep capture alive)
                    cap.log(f"ACTIVATE failed: {exc}")
                next_activate += ACTIVATE_PERIOD_SECONDS
            await asyncio.sleep(0.2)

        cap.log(f"{now_iso()} capture window complete")
    except Exception as exc:  # noqa: BLE001 (research script; never abort variant B)
        cap.log(f"ERROR: variant failed with {type(exc).__name__}: {exc}")
    finally:
        try:
            await asyncio.wait_for(client.disconnect(), timeout=20.0)
            cap.log(f"{now_iso()} disconnected")
        except Exception as exc:  # noqa: BLE001 (research script; never abort variant B)
            cap.log(f"disconnect warning: {type(exc).__name__}: {exc}")

    # --- save run log (gitignored evidence; no MAC/secret bytes) ---
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = session_id()
    log_path = LOG_DIR / f"r11_mailbox_0105_probe_{variant}_{stamp}.log"
    log_path.write_text("\n".join(cap.events) + "\n", encoding="utf-8")
    cap.log(f"Run log: {log_path}")

    # --- save DATA fixture (no MAC inside) if any DATA notifications arrived ---
    if cap.data_notifications:
        FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
        fixture_path = FIXTURE_DIR / f"r11_mailbox_0105_variant{variant}_{stamp}.hex"
        t0 = cap.data_notifications[0][0]
        gatt_lines = [
            "  CHAR 30390101-4e55-4c10-9dce-b654f35fdf99 handle=COMMAND properties=indicate,write",
            "  CHAR 30390102-4e55-4c10-9dce-b654f35fdf99 handle=DATA properties=notify",
            "  CHAR 30390201-4e55-4c10-9dce-b654f35fdf99 handle=AUTH properties=write,read",
        ]
        rel_notifications = [
            (t - t0, size, data) for t, size, data in cap.data_notifications
        ]
        saved = cap.data_notifications
        cap.data_notifications = rel_notifications  # type: ignore[assignment]
        fixture_text = cap.fixture_text(cmd_write_monotonic - start, gatt_lines)
        cap.data_notifications = saved
        fixture_path.write_text(fixture_text, encoding="utf-8")
        cap.log(
            f"Fixture: {fixture_path} ({len(rel_notifications)} DATA notification(s))"
        )
    else:
        cap.log(f"Variant {variant}: no DATA notifications; no fixture saved.")

    return cap
async def main() -> int:
    parser = argparse.ArgumentParser(
        description="Probe Flow 2 history download via AUTH mailbox replay + 01 05 00.\n"
        "Sequence: connect -> subscribe -> read AUTH mailbox -> replay exact value -> "
        "write 01 05 00 -> capture 90 s. Variant B adds ACTIVATE 02 every 5 s.",
    )
    parser.add_argument("--address", help="Flow 2 BLE device address (scanned if omitted)")
    parser.add_argument(
        "--capture-seconds",
        type=float,
        default=CAPTURE_SECONDS_DEFAULT,
        help=f"Notification capture duration per variant in seconds (default: {CAPTURE_SECONDS_DEFAULT})",
    )
    args = parser.parse_args()

    address = args.address
    if address is None:
        device = await find_flow_device()
        if device is None:
            print("No Flow 2 device found in range. Pass --address <addr>.")
            return 1
        address = device.address
        print(f"Found Flow 2: {address}")

    cap_a = await run_variant("A", address, args.capture_seconds, use_activate=False)
    await asyncio.sleep(INTER_VARIANT_GAP_SECONDS)
    cap_b = await run_variant("B", address, args.capture_seconds, use_activate=True)

    print("=== RESULT ===")
    print(
        f"Variant A (mailbox replay + 01 05 00, no keep-alive): "
        f"{len(cap_a.data_notifications)} DATA notification(s), "
        f"{len(cap_a.command_indications)} COMMAND indication(s)"
    )
    print(
        f"Variant B (mailbox replay + 01 05 00, ACTIVATE 02 every 5 s): "
        f"{len(cap_b.data_notifications)} DATA notification(s), "
        f"{len(cap_b.command_indications)} COMMAND indication(s)"
    )
    if cap_a.data_notifications or cap_b.data_notifications:
        print(
            "CONCLUSION: AUTH mailbox replay + 01 05 00 produced history DATA "
            "notifications on this hardware — fixture(s) saved in tests/fixtures/."
        )
    else:
        print(
            "CONCLUSION: AUTH mailbox replay + 01 05 00 did NOT produce DATA "
            "notifications in either variant — history download still not "
            "reproducible from this PC dongle."
        )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
# END