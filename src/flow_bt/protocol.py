"""Protocol utilities for decoding Flow 2 data packets."""
from __future__ import annotations

import struct

from .constants import (
    LIVE_7BYTE_FOOTER,
    LIVE_7BYTE_HEADER,
    LIVE_DATA_PACKET_SIZE,
    LIVE_DATA_PACKET_SIZE_7BYTE,
)


def decode_live_pm_value(data: bytes) -> float | None:
    """Decode PM2.5 value from a live data packet.

    Supports two packet formats observed on Flow 2 hardware:

    * 20-byte packet (synthetic/legacy): float32 LE PM2.5 at offset 8.
    * 7-byte packet (real hardware): ``01 02 00`` header, uint16 LE
      PM2.5*1000 at offset 3, ``00 00`` footer.  PM2.5 =
      uint16_LE(data[3:5]) / 1000.0.

    Args:
        data: Live data packet bytes (7 or 20 bytes).

    Returns:
        PM2.5 value in µg/m³, or None if decoding fails or the packet
        does not match a known live-packet format.
    """
    if len(data) == LIVE_DATA_PACKET_SIZE:
        # 20-byte packet: float32 LE at offset 8-11
        try:
            return float(struct.unpack("<f", data[8:12])[0])
        except struct.error:
            return None

    if len(data) == LIVE_DATA_PACKET_SIZE_7BYTE:
        # 7-byte packet: validate header/footer pattern, then
        # uint16 LE PM2.5*1000 at offset 3-4
        if data[0:3] != LIVE_7BYTE_HEADER or data[5:7] != LIVE_7BYTE_FOOTER:
            return None
        try:
            pm_raw = int(struct.unpack("<H", data[3:5])[0])
            return pm_raw / 1000.0
        except struct.error:
            return None

    return None