"""Protocol constants for Flow 2 BLE communication."""

from __future__ import annotations

import struct
from typing import Final

# Characteristic UUIDs
UUID_AUTH: Final[str] = "30390201-4E55-4C10-9DCE-B654F35FDF99"
UUID_COMMAND: Final[str] = "30390101-4E55-4C10-9DCE-B654F35FDF99"
UUID_DATA: Final[str] = "30390102-4E55-4C10-9DCE-B654F35FDF99"
UUID_BATTERY: Final[str] = "00002a19-0000-1000-8000-00805f9b34fb"

# Authentication
# NOTE: the static AUTH_KEY is obsolete (see docs/handoffs/R13.md and
# docs/research/auth-value-structure.md); the device expects a fresh
# time-payload AUTH value on each connection via build_auth_payload() below.


def build_auth_payload(unix_seconds: int) -> bytes:
    """Build the 8-byte time-payload AUTH value for the Flow 2.

    Layout (research R13, verified on real hardware -- see
    docs/handoffs/R13.md and docs/research/auth-value-structure.md):

      * Bytes 0-3: ``unix_seconds``, uint32 little-endian.
      * Bytes 4-7: ``ms_since_UTC_midnight``, uint32 little-endian,
        derived as ``int((unix_seconds % 86400) * 1000)`` from the same
        clock sample as ``unix_seconds``.

    Invariant (holds for every verified sample)::

        ms_today // 1000 == unix_seconds % 86400

    Args:
        unix_seconds: Unix epoch seconds (UTC) to embed in the payload.

    Returns:
        8-byte AUTH payload ready to write to the AUTH characteristic as a
        Write Request.

    Raises:
        ValueError: If unix_seconds is outside the unsigned 32-bit range.
    """
    if not 0 <= unix_seconds <= 0xFFFFFFFF:
        raise ValueError("unix_seconds must fit an unsigned 32-bit integer")
    ms_today = (unix_seconds % 86400) * 1000
    return struct.pack("<II", unix_seconds, ms_today)

# Commands
CMD_ACTIVATE: Final[bytes] = bytes([0x02])
# CMD_STATUS_PREAMBLE (0x03) is the second half of the COMMAND preamble in the
# proven R13 positive-control sequence: AUTH (time payload) -> 0x02 -> 0x03 ->
# 01 05 00. See docs/handoffs/R13.md (V1) and docs/research/r10_att_timeline.md.
CMD_STATUS_PREAMBLE: Final[bytes] = bytes([0x03])
# History download command grammar, recovered from the R10 bugreport capture
# (docs/research/command-write-inventory.md section 9; docs/handoffs/R10.md):
#   * ``01 05 00`` (CMD_FETCH_HISTORY) starts the history DATA stream on the
#     COMMAND characteristic (bare ``0x06`` is never observed on the wire).
#   * Pagination uses ``06 <4-byte cursor>`` (CMD_HISTORY_PAGE), but the
#     cursor is an opaque device-issued token: the 91 observed cursors are all
#     distinct and non-monotonic, so the PC cannot synthesise them. The client
#     therefore re-sends CMD_FETCH_HISTORY when the data flow stalls, mirroring
#     the capture where the app re-sends ``01 05 00`` every cycle.
CMD_FETCH_HISTORY: Final[bytes] = bytes([0x01, 0x05, 0x00])
CMD_HISTORY_PAGE: Final[bytes] = bytes([0x06])

# Packet sizes
# LIVE_DATA_PACKET_SIZE (20-byte float32) is the synthetic/legacy format:
# it was never observed on real Flow 2 hardware (real devices emit the
# 7-byte 01 02 00 XX XX 00 00 live packet). Kept only so legacy/synthetic
# fixtures still decode; see decode_live_pm_value().
LIVE_DATA_PACKET_SIZE: Final[int] = 20
LIVE_DATA_PACKET_SIZE_7BYTE: Final[int] = 7

# 7-byte live packet pattern observed on real Flow 2 hardware:
#   [0x01][0x02][0x00][uint16 LE PM2.5*1000][0x00][0x00]
LIVE_7BYTE_HEADER: Final[bytes] = bytes([0x01, 0x02, 0x00])
LIVE_7BYTE_FOOTER: Final[bytes] = bytes([0x00, 0x00])