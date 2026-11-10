#!/usr/bin/env python3
"""
Research probe: read the Flow 2 AUTH characteristic immediately after
connecting, across 3 separate connect/disconnect cycles. On cycle 3 the
static AUTH_KEY is written to the AUTH characteristic and the characteristic
is read again, to check whether the AUTH value is a per-connection challenge
nonce (value changes after the write) or a static value.

New hypothesis (per the issue): OS pairing is NOT the differentiator — the app
talks to the sensor unpaired. The AUTH characteristic (handle 43 on this
device, props read+write) may serve a challenge nonce that the app reads
before writing its per-session response derived from the static AUTH_KEY.
Previous capture analysis only looked at writes; this probe looks at reads.

Usage (Windows PC with the Bluetooth dongle, Flow 2 in range, phone's BT off):
    python research/auth_read_probe.py <MAC_ADDRESS>

The MAC address is taken from the command line only and is never written to
any committed file. All output is saved to research/captures/ with a dated
filename and mirrored to stdout. Errors are logged as findings: an
insufficient-authentication error on the AUTH read is itself informative.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

from bleak import BleakClient
from bleak.backends.characteristic import BleakGATTCharacteristic

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

CAPTURE_DIR = REPO_ROOT / "research" / "captures"
CONNECT_TIMEOUT = 30.0
READ_TIMEOUT = 25.0
WRITE_TIMEOUT = 25.0
DISCONNECT_TIMEOUT = 15.0
CYCLE_GAP = 1.0


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class ProbeLog:
    """Writes every line to both the capture log file and stdout."""

    def __init__(self, path: Path) -> None:
        self.file = path.open("w", encoding="utf-8")

    def log(self, msg: str) -> None:
        line = f"[{utc_now()}] {msg}\n"
        self.file.write(line)
        self.file.flush()
        print(line, end="")

    def __call__(self, msg: str) -> None:
        self.log(msg)

    def close(self) -> None:
        self.file.close()


async def read_auth(
    client: BleakClient, char: BleakGATTCharacteristic
) -> tuple[bool, bytes | None, str]:
    """Read the AUTH characteristic.

    Returns (ok, data_or_none, error_text). Any exception (including an
    insufficient-authentication error from the OS/stack) is reported as a
    finding rather than raised.
    """
    try:
        data = await asyncio.wait_for(client.read_gatt_char(char), timeout=READ_TIMEOUT)
        return True, bytes(data), ""
    except Exception as exc:  # noqa: BLE001 - log every BLE failure as a finding
        return False, None, f"{type(exc).__name__}: {exc}"


async def write_auth(
    client: BleakClient, char: BleakGATTCharacteristic, value: bytes
) -> tuple[bool, str]:
    """Write AUTH value with response. Returns (ok, error_text)."""
    try:
        await asyncio.wait_for(
            client.write_gatt_char(char, value, response=True), timeout=WRITE_TIMEOUT
        )
        return True, ""
    except Exception as exc:  # noqa: BLE001 - log every BLE failure as a finding
        return False, f"{type(exc).__name__}: {exc}"


async def probe_cycle(
    client: BleakClient,
    cycle: int,
    log: ProbeLog,
    uuid_auth: str,
    write_key: bytes,
) -> dict[str, object]:
    """Run one connect -> read AUTH [-> write AUTH_KEY -> read AUTH] cycle."""
    result: dict[str, object] = {"cycle": cycle}
    log(f"=== Cycle {cycle}/3: connecting ===")
    try:
        await asyncio.wait_for(client.connect(), timeout=CONNECT_TIMEOUT)
    except Exception as exc:  # noqa: BLE001
        log(f"cycle {cycle}: FINDING: connect failed: {type(exc).__name__}: {exc}")
        return result
    log(f"cycle {cycle}: connected")
    try:
        svcs = client.services
        char = svcs.get_characteristic(uuid_auth)
        if char is None:
            log(
                f"cycle {cycle}: FINDING: AUTH characteristic {uuid_auth} not "
                f"found in discovered GATT table"
            )
            return result
        log(
            f"cycle {cycle}: AUTH handle={char.handle} "
            f"props={sorted(char.properties or [])}"
        )

        # 1. Read AUTH immediately after connecting.
        ok, data, err = await read_auth(client, char)
        if ok:
            hex_text = data.hex(" ")
            result["pre_write_hex"] = hex_text
            result["pre_write_len"] = len(data)
            log(f"cycle {cycle}: AUTH read OK len={len(data)} hex={hex_text}")
        else:
            result["pre_write_error"] = err
            log(f"cycle {cycle}: FINDING: AUTH read failed: {err}")
            return result

        # 2. Cycle 3 only: write the static AUTH_KEY, then read AUTH again.
        if cycle == 3:
            ok_write, write_err = await write_auth(client, char, write_key)
            if ok_write:
                log("cycle 3: AUTH_KEY write (response=True) accepted by device")
            else:
                log(f"cycle 3: FINDING: AUTH_KEY write failed: {write_err}")
                result["write_error"] = write_err
                return result
            ok2, data2, err2 = await read_auth(client, char)
            if ok2:
                hex2 = data2.hex(" ")
                result["post_write_hex"] = hex2
                result["post_write_len"] = len(data2)
                changed = data2 != data
                result["changed_after_write"] = changed
                log(
                    f"cycle 3: AUTH re-read after AUTH_KEY write "
                    f"len={len(data2)} hex={hex2}"
                )
                log(
                    f"cycle 3: FINDING: AUTH value "
                    f"{'CHANGED' if changed else 'UNCHANGED'} "
                    f"after writing AUTH_KEY"
                )
            else:
                result["post_write_error"] = err2
                log(f"cycle 3: FINDING: AUTH re-read after write failed: {err2}")
    finally:
        if client.is_connected:
            try:
                await asyncio.wait_for(
                    client.disconnect(), timeout=DISCONNECT_TIMEOUT
                )
                log(f"cycle {cycle}: disconnected")
            except Exception as exc:  # noqa: BLE001
                log(
                    f"cycle {cycle}: FINDING: disconnect failed: "
                    f"{type(exc).__name__}: {exc}"
                )
        else:
            log(f"cycle {cycle}: disconnect (already disconnected)")
    return result


async def run(mac: str, log: ProbeLog) -> None:
    from flow_bt.constants import AUTH_KEY, UUID_AUTH

    log("auth_read_probe: AUTH-read probe across connect/disconnect cycles")
    log("AUTH characteristic UUID: " + str(UUID_AUTH))
    log("Target MAC: supplied via command line (not recorded in this log)")
    log("Plan: 3 connect/disconnect cycles; read AUTH immediately after each "
        "connect; cycle 3 also writes AUTH_KEY then re-reads AUTH.")

    pre_values: list[tuple[int, bytes]] = []
    post_write_cycle3: bytes | None = None

    for cycle in (1, 2, 3):
        client = BleakClient(mac, timeout=CONNECT_TIMEOUT)
        result = await probe_cycle(client, cycle, log, str(UUID_AUTH), AUTH_KEY)
        pre = result.get("pre_write_hex")
        if pre is not None:
            pre_values.append((cycle, bytes.fromhex(pre.replace(" ", ""))))
        if result.get("post_write_hex") is not None:
            post_write_cycle3 = bytes.fromhex(
                result["post_write_hex"].replace(" ", "")
            )
        if cycle < 3:
            log(
                f"--- end of cycle {cycle}, waiting {CYCLE_GAP}s ---"
            )
            await asyncio.sleep(CYCLE_GAP)

    # Summary + cross-connection comparison.
    log("=== SUMMARY ===")
    log(f"Successful AUTH pre-reads: {len(pre_values)}/3")
    for cycle, value in pre_values:
        log(f"  cycle {cycle}: AUTH read hex={value.hex(' ')} len={len(value)}")
    if len(pre_values) >= 2:
        all_same = all(value == pre_values[0][1] for _, value in pre_values)
        log(
            f"FINDING: AUTH value is {'IDENTICAL' if all_same else 'DIFFERENT'} "
            f"across connections"
        )
    elif pre_values:
        log("FINDING: only one successful AUTH pre-read")
    if post_write_cycle3 is not None and pre_values:
        last_pre = pre_values[-1][1]
        same = post_write_cycle3 == last_pre
        log(
            f"  cycle 3 post-write AUTH hex={post_write_cycle3.hex(' ')} "
            f"len={len(post_write_cycle3)}"
        )
        log(
            f"FINDING: AUTH value is {'UNCHANGED' if same else 'CHANGED'} "
            f"after writing the static AUTH_KEY"
        )
    log("=== END ===")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Probe the Flow 2 AUTH characteristic across connect cycles."
    )
    parser.add_argument(
        "mac",
        help="Flow 2 MAC address (runtime only; never written to committed files)",
    )
    args = parser.parse_args()

    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    log_path = CAPTURE_DIR / f"auth_read_probe_{stamp}.log"
    log = ProbeLog(log_path)
    try:
        asyncio.run(run(args.mac, log))
    finally:
        log.close()
    print(f"Log written to {log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())