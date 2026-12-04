"""Protocol utilities for decoding Flow 2 data packets.

Handles both live PM2.5 packets (7-byte uint16 format observed on real
hardware, plus a 20-byte float32 legacy format) and history records carried
in DATA notifications.

Candidate history record layout (research R4, MEDIUM confidence — see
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

The current heuristic treats candidate records as variable-length. It chooses
boundaries at plausible subsequent headers; these may also occur inside a
payload. Neither the true framing nor channel mappings are established.
"""
from __future__ import annotations

import math
import struct
import time
from dataclasses import dataclass
from itertools import chain, pairwise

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

_HISTORY_HEADER = struct.Struct("<BIf")
RECORD_HEADER_SIZE: int = _HISTORY_HEADER.size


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

    Scans *data* for candidate starts (a known type followed by a plausible
    timestamp), then slices each candidate up to the next candidate or EOF.
    Overlapping candidates discard the earlier one; bytes before the first
    candidate are ignored. Trailing bytes are included in the last record's
    extra field. False starts and malformed values are possible: this is a
    heuristic, not a verified decoder. Retain raw bytes for reanalysis.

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

    Raises:
        ValueError: If the timestamp bounds are inverted.
    """
    if ts_lo is None:
        ts_lo = HISTORY_TS_FLOOR
    if ts_hi is None:
        ts_hi = int(time.time()) + HISTORY_FUTURE_TOLERANCE_S

    if ts_lo > ts_hi:
        raise ValueError("ts_lo must be less than or equal to ts_hi")

    # Yield the same candidates as the original scanner without keeping an
    # extra list of offsets proportional to the length of the download.
    starts = (
        offset
        for offset in range(len(data) - RECORD_HEADER_SIZE + 1)
        if data[offset] in HISTORY_RECORD_TYPES
        and ts_lo <= struct.unpack_from("<I", data, offset + 1)[0] <= ts_hi
    )
    records: list[HistoryRecord] = []
    for start, end in pairwise(chain(starts, (len(data),))):
        if end - start < RECORD_HEADER_SIZE:
            continue
        record_type, timestamp, value = _HISTORY_HEADER.unpack_from(data, start)
        records.append(
            HistoryRecord(
                record_type=record_type,
                timestamp=timestamp,
                value=value,
                extra=data[start + RECORD_HEADER_SIZE : end],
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
        PM2.5 value in µg/m³, or None for an unrecognised packet or a
        nonfinite/negative legacy value.
    """
    if len(data) == LIVE_DATA_PACKET_SIZE:
        # Legacy/synthetic packets have no validated header.
        value = float(struct.unpack_from("<f", data, 8)[0])
        return value if math.isfinite(value) and value >= 0 else None

    if (
        len(data) == LIVE_DATA_PACKET_SIZE_7BYTE
        and data[:3] == LIVE_7BYTE_HEADER
        and data[5:] == LIVE_7BYTE_FOOTER
    ):
        return int(struct.unpack_from("<H", data, 3)[0]) / 1000.0

    return None
