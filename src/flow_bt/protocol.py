"""Protocol utilities for decoding Flow 2 data packets.

Handles both live PM2.5 packets (7-byte uint16 format observed on real
hardware, plus a 20-byte float32 legacy format) and history records carried
in DATA notifications.

History record layout (research R4, MEDIUM confidence — see
docs/research/history-record-layout.md):

    [type:1][timestamp:4 LE][value:4 LE float32][extra:N]

- ``type`` (1 byte): record channel / kind code. Observed set
  {0x00, 0x01, 0x02, 0x03, 0x04, 0x06, 0x07, 0x08, 0x0d}.
- ``timestamp`` (4 bytes, LE uint32): Unix-epoch seconds. Records are
  accepted within a dynamic plausibility window (see
  :func:`parse_history_records`): a fixed floor well before any Flow 2
  data, up to 48 hours into the future to tolerate device-clock skew. A
  previously hardcoded November-2026 upper bound silently expired on
  2026-11-12T18:05:52Z and dropped every newer record.
- ``value`` (4 bytes, LE float32): sensor reading for that channel.
- ``extra`` (N >= 0 bytes): trailing bytes of uncertain meaning. The dominant
  record length is 13 bytes, i.e. N = 4 extra bytes.

Records are variable-length and packed back-to-back inside DATA notifications.
A record's extent runs from its type byte up to (but not including) the next
record's type byte, or the end of the reassembled stream for the final record.
"""
from __future__ import annotations

import struct
import time
from dataclasses import dataclass

from .constants import (
    LIVE_7BYTE_FOOTER,
    LIVE_7BYTE_HEADER,
    LIVE_DATA_PACKET_SIZE,
    LIVE_DATA_PACKET_SIZE_7BYTE,
)

# Record type codes observed in the Nov-9 app capture (research R4).
# 0x00 was seen once; treated as valid to avoid dropping genuine records.
HISTORY_RECORD_TYPES: frozenset[int] = frozenset(
    {0x00, 0x01, 0x02, 0x03, 0x04, 0x06, 0x07, 0x08, 0x0D}
)

# Plausible Unix-epoch window for Flow 2 history records.
#
# The window is dynamic, computed at call time: a hardcoded upper bound
# silently expires — the previous ``0x6AF60000`` cap (2026-11-12T18:05:52Z)
# caused every newer record to be dropped (see docs/handoffs/C7.md and the
# C8 fix). Records are accepted from a fixed sane floor (September 2020,
# well before any Flow 2 data) up to 48 hours into the future, allowing for
# modest device-clock skew. Callers may override both bounds with the
# ``ts_lo``/``ts_hi`` keyword arguments of :func:`parse_history_records`.
# Used to distinguish real record starts from byte sequences that merely look
# like a timestamp inside a record's ``extra`` field.
HISTORY_TS_FLOOR: int = 1600000000  # September 2020 — fixed sane floor
HISTORY_FUTURE_TOLERANCE_S: int = 48 * 3600  # records may carry future skew

RECORD_HEADER_SIZE: int = 9  # type(1) + timestamp(4) + value(4)


@dataclass
class HistoryRecord:
    """A single history record parsed from a DATA notification stream.

    Attributes:
        record_type: 1-byte channel / kind code.
        timestamp: Unix-epoch seconds (LE uint32).
        value: Sensor reading (LE float32).
        extra: Trailing bytes of uncertain meaning (empty for 9-byte records).
        offset: Byte offset of this record's type byte within the reassembled
            stream passed to :func:`parse_history_records`.
    """

    record_type: int
    timestamp: int
    value: float
    extra: bytes
    offset: int


def parse_history_records(
    data: bytes,
    *,
    ts_lo: int | None = None,
    ts_hi: int | None = None,
) -> list[HistoryRecord]:
    """Parse history records from a reassembled stream of DATA notification bytes.

    Scans *data* for record starts (a valid type byte followed by a LE uint32
    timestamp in the plausible range), then slices each record from one start
    to the next. Records are variable-length; the final record runs to the end
    of *data*. Trailing bytes that do not contain a complete record header are
    silently skipped rather than raised.

    Args:
        data: Reassembled bytes from one or more DATA notifications (handle
            0x0028), in capture/delivery order.
        ts_lo: Inclusive lower bound on the record timestamp (Unix seconds).
            Defaults to :data:`HISTORY_TS_FLOOR`.
        ts_hi: Inclusive upper bound on the record timestamp (Unix seconds).
            Defaults to ``int(time.time()) + HISTORY_FUTURE_TOLERANCE_S``.

    Returns:
        List of :class:`HistoryRecord` instances, in stream order. May be empty
        if *data* contains no recognizable records.
    """
    if ts_lo is None:
        ts_lo = HISTORY_TS_FLOOR
    if ts_hi is None:
        ts_hi = int(time.time()) + HISTORY_FUTURE_TOLERANCE_S

    records: list[HistoryRecord] = []
    n = len(data)

    # Locate every record start: valid type byte + plausible timestamp.
    starts: list[int] = []
    i = 0
    while i <= n - RECORD_HEADER_SIZE:
        if data[i] in HISTORY_RECORD_TYPES:
            ts = struct.unpack_from("<I", data, i + 1)[0]
            if ts_lo <= ts <= ts_hi:
                starts.append(i)
        i += 1

    # Slice each record from its start to the next start (or end of stream).
    for idx, start in enumerate(starts):
        end = starts[idx + 1] if idx + 1 < len(starts) else n
        rec_len = end - start
        if rec_len < RECORD_HEADER_SIZE:
            # Truncated header — not enough bytes for type+ts+value.
            continue
        record_type = data[start]
        timestamp = struct.unpack_from("<I", data, start + 1)[0]
        value = struct.unpack_from("<f", data, start + 5)[0]
        extra = data[start + RECORD_HEADER_SIZE : end]
        records.append(
            HistoryRecord(
                record_type=record_type,
                timestamp=timestamp,
                value=value,
                extra=extra,
                offset=start,
            )
        )

    return records


def decode_live_pm_value(data: bytes) -> float | None:
    """Decode PM2.5 value from a live data packet.

    Supports two packet formats:

    * 20-byte packet (synthetic/legacy only -- never observed on real Flow 2
      hardware): float32 LE PM2.5 at offset 8. Kept so legacy/synthetic
      fixtures still decode.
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