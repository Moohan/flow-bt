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
# NOTE: AUTH_KEY (static 8-byte value) is obsolete -- the device expects a
# fresh time-payload AUTH value on each connection. See docs/handoffs/R13.md
# and docs/research/auth-value-structure.md for the time-sync model, and
# build_auth_payload() below for the constructor.
AUTH_KEY: Final[bytes] = bytes([0xA5, 0x97, 0x14, 0x69, 0x30, 0xB0, 0x13, 0x03])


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
    """
    ms_today = int((unix_seconds % 86400) * 1000)
    return struct.pack("<II", unix_seconds, ms_today)

# Commands
CMD_ACTIVATE: Final[bytes] = bytes([0x02])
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
LIVE_DATA_PACKET_SIZE: Final[int] = 20
LIVE_DATA_PACKET_SIZE_7BYTE: Final[int] = 7

# 7-byte live packet pattern observed on real Flow 2 hardware:
#   [0x01][0x02][0x00][uint16 LE PM2.5*1000][0x00][0x00]
LIVE_7BYTE_HEADER: Final[bytes] = bytes([0x01, 0x02, 0x00])
LIVE_7BYTE_FOOTER: Final[bytes] = bytes([0x00, 0x00])