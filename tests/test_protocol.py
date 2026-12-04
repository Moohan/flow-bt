"""Tests for protocol utilities."""

import math
import struct
import time
from datetime import UTC, datetime

import pytest

from flow_bt.protocol import decode_live_pm_value, parse_history_records


class TestDecodeLivePMValue:
    """Tests for PM2.5 value decoding from live data packets."""

    def test_valid_pm_value_normal(self) -> None:
        """Test decoding a normal PM2.5 value (20-byte float32 format)."""
        packet = bytearray(20)
        struct.pack_into("<f", packet, 8, 12.5)

        result = decode_live_pm_value(bytes(packet))
        assert result is not None
        assert abs(result - 12.5) < 0.001

    def test_valid_pm_value_zero(self) -> None:
        """Test decoding zero PM2.5 value (20-byte float32 format)."""
        packet = bytearray(20)
        struct.pack_into("<f", packet, 8, 0.0)

        result = decode_live_pm_value(bytes(packet))
        assert result is not None
        assert abs(result - 0.0) < 0.001

    def test_invalid_packet_too_short(self) -> None:
        """Test that packets shorter than 7 bytes return None."""
        packet = b"\x00" * 6
        result = decode_live_pm_value(packet)
        assert result is None

    def test_invalid_packet_too_long(self) -> None:
        """Test that packets longer than 20 bytes return None."""
        packet = b"\x00" * 21
        result = decode_live_pm_value(packet)
        assert result is None

    def test_invalid_packet_empty(self) -> None:
        """Test that empty packets return None."""
        packet = b""
        result = decode_live_pm_value(packet)
        assert result is None

    # ------------------------------------------------------------------
    # 7-byte live packet format (real hardware): 01 02 00 XX XX 00 00
    # ------------------------------------------------------------------

    def test_valid_7byte_pm_value(self) -> None:
        """Test decoding a 7-byte live packet (uint16 LE PM2.5*1000 at offset 3).

        Matches real capture attempt 2: 01 02 00 80 3a 00 00 -> 14.976 µg/m³.
        """
        packet = bytes([0x01, 0x02, 0x00, 0x80, 0x3A, 0x00, 0x00])
        result = decode_live_pm_value(packet)
        assert result is not None
        assert abs(result - 14.976) < 0.001

    def test_valid_7byte_pm_value_zero(self) -> None:
        """Test decoding a 7-byte live packet with zero PM2.5."""
        packet = bytes([0x01, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00])
        result = decode_live_pm_value(packet)
        assert result is not None
        assert abs(result - 0.0) < 0.001

    def test_valid_7byte_pm_value_high(self) -> None:
        """Test decoding a 7-byte live packet with a high PM2.5 value.

        Matches live-polish COMMAND indication: 01 02 00 c0 84 00 00
        -> 33.984 µg/m³ (0x84c0 LE = 33984).
        """
        packet = bytes([0x01, 0x02, 0x00, 0xC0, 0x84, 0x00, 0x00])
        result = decode_live_pm_value(packet)
        assert result is not None
        assert abs(result - 33.984) < 0.001

    def test_valid_7byte_pm_value_15_36(self) -> None:
        """Test decoding a 7-byte live packet (matches real capture attempt 3).

        01 02 00 00 3c 00 00 -> 15.36 µg/m³.
        """
        packet = bytes([0x01, 0x02, 0x00, 0x00, 0x3C, 0x00, 0x00])
        result = decode_live_pm_value(packet)
        assert result is not None
        assert abs(result - 15.36) < 0.001

    def test_7byte_invalid_header(self) -> None:
        """Test that a 7-byte packet with wrong header returns None."""
        packet = bytes([0x00, 0x02, 0x00, 0x80, 0x3A, 0x00, 0x00])
        result = decode_live_pm_value(packet)
        assert result is None

    def test_7byte_invalid_footer(self) -> None:
        """Test that a 7-byte packet with wrong footer returns None."""
        packet = bytes([0x01, 0x02, 0x00, 0x80, 0x3A, 0x00, 0x01])
        result = decode_live_pm_value(packet)
        assert result is None

    def test_7byte_wrong_size_six_bytes(self) -> None:
        """Test that a 6-byte packet returns None."""
        packet = bytes([0x01, 0x02, 0x00, 0x80, 0x3A, 0x00])
        result = decode_live_pm_value(packet)
        assert result is None

    def test_7byte_wrong_size_eight_bytes(self) -> None:
        """Test that an 8-byte packet returns None."""
        packet = bytes([0x01, 0x02, 0x00, 0x80, 0x3A, 0x00, 0x00, 0x00])
        result = decode_live_pm_value(packet)
        assert result is None


# ---------------------------------------------------------------------------
# History record parsing (research R4: [type:1][ts:4 LE][value:4 LE f32][extra:N])
# ---------------------------------------------------------------------------


def _make_record(
    record_type: int, timestamp: int, value: float, extra: bytes = b""
) -> bytes:
    """Build a single history record: type + ts(LE) + value(LE f32) + extra."""
    return (
        bytes([record_type])
        + struct.pack("<I", timestamp)
        + struct.pack("<f", value)
        + extra
    )


class TestParseHistoryRecords:
    """Tests for history record parsing from reassembled DATA streams."""

    def test_single_13_byte_record(self) -> None:
        """A dominant 13-byte record: type + timestamp + value + 4 extra bytes."""
        data = _make_record(0x03, 0x6AF1BAEF, 2.0, b"\x03\x03\x00\x00")
        records = parse_history_records(data)
        assert len(records) == 1
        r = records[0]
        assert r.record_type == 0x03
        assert r.timestamp == 0x6AF1BAEF
        assert abs(r.value - 2.0) < 0.001
        assert r.extra == b"\x03\x03\x00\x00"
        assert r.offset == 0

    def test_multiple_packed_records(self) -> None:
        """Several records packed back-to-back are each sliced correctly."""
        data = (
            _make_record(0x01, 0x6AF1BBDE, 5.2908, b"\x01\x04\x01\x01")
            + _make_record(0x02, 0x6AF1BBDE, 224.0, b"\x01\x04\x01\x01")
            + _make_record(0x08, 0x6AF1BBDE, 100.0, b"\x05\x04\x00\x00")
        )
        records = parse_history_records(data)
        assert len(records) == 3
        assert records[0].record_type == 0x01
        assert abs(records[0].value - 5.2908) < 0.001
        assert records[1].record_type == 0x02
        assert abs(records[1].value - 224.0) < 0.001
        assert records[2].record_type == 0x08
        assert abs(records[2].value - 100.0) < 0.001
        assert records[0].offset == 0
        assert records[1].offset == 13
        assert records[2].offset == 26

    def test_nine_byte_record_no_extra(self) -> None:
        """A minimal 9-byte record (type+ts+value, no extra) parses cleanly."""
        data = _make_record(0x02, 0x6AF1C323, 215.0)
        records = parse_history_records(data)
        assert len(records) == 1
        r = records[0]
        assert r.record_type == 0x02
        assert r.timestamp == 0x6AF1C323
        assert abs(r.value - 215.0) < 0.001
        assert r.extra == b""

    def test_empty_data(self) -> None:
        """Empty input yields no records, no exception."""
        assert parse_history_records(b"") == []

    def test_too_short_for_header(self) -> None:
        """Fewer than 9 bytes yields no records."""
        assert parse_history_records(b"\x03\xef\xba") == []
        assert parse_history_records(b"\x03\xef\xba\xf1\x6a\x00\x00") == []

    def test_invalid_type_byte_skipped(self) -> None:
        """A byte that is not a known record type does not start a record."""
        data = bytes([0xFF]) + struct.pack("<I", 0x6AF1BAEF) + struct.pack("<f", 2.0)
        assert parse_history_records(data) == []

    def test_implausible_timestamp_skipped(self) -> None:
        """A valid type byte with an out-of-range timestamp is not a record."""
        assert parse_history_records(
            _make_record(0x03, 0x00000000, 2.0), ts_hi=0x6AF60000
        ) == []
        assert parse_history_records(
            _make_record(0x03, 0x70000000, 2.0), ts_hi=0x6AF60000
        ) == []

    def test_truncated_trailing_bytes_preserved_as_extra(self) -> None:
        """An incomplete trailing candidate is retained in the last extra field."""
        valid = _make_record(0x03, 0x6AF1BAEF, 2.0, b"\x03\x03\x00\x00")
        records = parse_history_records(valid + b"\x03\xef\xba")
        assert len(records) == 1
        assert records[0].value == 2.0
        assert records[0].extra == b"\x03\x03\x00\x00\x03\xef\xba"

    def test_extra_bytes_containing_fake_ts_do_not_split_record(self) -> None:
        """Bytes inside ``extra`` that look like type+ts do not start a record."""
        fake_extra = bytes([0x03]) + struct.pack("<I", 0x6AF1C000)
        data = _make_record(0x01, 0x6AF1BAEF, 10.0, fake_extra)
        records = parse_history_records(data)
        assert len(records) == 1
        assert records[0].extra == fake_extra

    def test_mixed_record_lengths(self) -> None:
        """Records of different lengths (9, 13, 15) parse with correct extents."""
        data = (
            _make_record(0x02, 0x6AF1C323, 215.0)
            + _make_record(0x03, 0x6AF1BAEF, 2.0, b"\x03\x03\x00\x00")
            + _make_record(0x08, 0x6AF1BBDE, 100.0, b"\x05\x04\x00\x00")
        )
        records = parse_history_records(data)
        assert len(records) == 3
        assert records[0].offset == 0
        assert records[0].extra == b""
        assert records[1].offset == 9
        assert records[1].extra == b"\x03\x03\x00\x00"
        assert records[2].offset == 22
        assert abs(records[2].value - 100.0) < 0.001

    def test_record_with_current_timestamp_parses(self) -> None:
        """A record stamped with the current time is inside the dynamic window."""
        now = int(time.time())
        data = _make_record(0x03, now, 2.0, b"\x03\x03\x00\x00")
        records = parse_history_records(data)
        assert len(records) == 1
        assert records[0].timestamp == now

    def test_record_thirty_days_future_is_rejected(self) -> None:
        """The default window tolerates ~48 h of skew; 30 days out is expired."""
        future = int(time.time()) + 30 * 24 * 3600
        assert parse_history_records(_make_record(0x03, future, 2.0)) == []

    def test_record_2017_below_floor_is_rejected(self) -> None:
        """A 2017 timestamp is below the fixed floor (September 2020)."""
        assert parse_history_records(_make_record(0x03, 1500000000, 2.0)) == []

    def test_explicit_ts_lo_ts_hi_override_defaults(self) -> None:
        """Explicit ts_lo/ts_hi override the dynamic defaults."""
        now = int(time.time())
        recent = _make_record(0x03, now, 2.0)
        ancient = _make_record(0x03, 1500000000, 2.0)
        assert len(parse_history_records(recent)) == 1
        assert parse_history_records(ancient) == []
        # Explicit bounds accept the ancient record...
        assert (
            len(parse_history_records(ancient, ts_lo=0, ts_hi=0xFFFFFFFF)) == 1
        )
        # ...and an explicit ts_hi below `now` rejects the recent record.
        assert parse_history_records(recent, ts_lo=0, ts_hi=now - 1) == []


class TestHistoryRecordFromFixture:
    """Integration-style tests parsing the real Nov-9 app-capture fixture."""

    def _load_stream(self, name: str) -> bytes:
        from pathlib import Path

        from tests.replay.fixture_loader import load_fixture

        fixture = Path(__file__).resolve().parent / "fixtures" / name
        data = load_fixture(fixture)
        return b"".join(notif.data for notif in data.notifications)

    def test_fixture_parses_all_notifications(self) -> None:
        """All 29 notifications concatenate into history records (research R4).

        The research scan found 179 timestamp-like positions, but one of them
        (stream offset 1834) is a false positive: it sits inside another
        record's ``extra`` bytes and has rec_len=5, below the 9-byte minimum
        header.  The parser correctly rejects it, yielding 178 valid records.
        """
        stream = self._load_stream("history_appcapture_20261109.hex")
        records = parse_history_records(stream)
        assert len(records) == 178

    def test_fixture_first_and_last_records(self) -> None:
        """First record matches capture evidence; last is the 9-byte end candidate."""
        stream = self._load_stream("history_appcapture_20261109.hex")
        records = parse_history_records(stream)

        # One false-positive start (offset 1834, rec_len=5) is correctly
        # rejected, so 178 valid records instead of the research scan's 179.
        assert len(records) == 178
        first = records[0]
        assert first.record_type == 0x03
        assert first.timestamp == 0x6AF1BAEF
        assert abs(first.value - 2.0) < 0.001
        assert first.extra == b"\x03\x03\x00\x00"

        last = records[-1]
        assert last.record_type == 0x02
        assert last.timestamp == 0x6AF1C323
        assert abs(last.value - 215.0) < 0.001
        assert last.extra == b""
        assert len(stream) - last.offset == 9  # 9-byte record to end of stream

    def test_fixture_all_values_finite(self) -> None:
        """No record in the fixture decodes to a non-finite float32."""
        stream = self._load_stream("history_appcapture_20261109.hex")
        records = parse_history_records(stream)
        assert all(math.isfinite(r.value) for r in records)

    def test_fixture_type_set_matches_research(self) -> None:
        """Observed type codes match research R4 type set."""
        stream = self._load_stream("history_appcapture_20261109.hex")
        records = parse_history_records(stream)
        types_seen = {r.record_type for r in records}
        expected = {0x00, 0x01, 0x02, 0x03, 0x04, 0x06, 0x07, 0x08, 0x0D}
        assert types_seen == expected

    def test_r13_fixture_reassembles_and_parses(self) -> None:
        """The R13 V1 fixture (3 DATA notifications, 244/244/52 bytes)
        reassembles into a 540-byte stream that parses into history records.

        Real-device evidence from docs/research/protocol.md: V1 produced 3 DATA
        notifications / 540 bytes after the time-payload AUTH + 02 + 03 +
        01 05 00 sequence.
        """
        stream = self._load_stream("history_r13_20261112_1103Z.hex")
        assert len(stream) == 540  # 244 + 244 + 52
        records = parse_history_records(stream)
        assert len(records) == 28
        # Every record decodes to a finite float32 value.
        import math

        assert all(math.isfinite(r.value) for r in records)
        # First record: type 0x02, Nov-12 timestamp, PM-like value.
        first = records[0]
        assert first.record_type == 0x02
        assert first.timestamp == 1794478570
        assert abs(first.value - 157.0) < 0.001
        # Last record ends exactly at the end of the reassembled stream.
        last = records[-1]
        assert len(stream) - last.offset >= 9

    def test_r10_capture_retains_baseline_heuristic(self) -> None:
        """Pin the large, ambiguous capture, not a claim of true framing."""
        stream = self._load_stream("history_r10_20261110_2044Z.hex")
        upper = int(datetime(2026, 12, 6, tzinfo=UTC).timestamp())
        records = parse_history_records(stream, ts_hi=upper)
        assert len(stream) == 43_912
        assert len(records) == 2_254
        extreme = next(record for record in records if record.offset == 8654)
        assert extreme.record_type == 0x02
        assert extreme.timestamp == 1762957625
        assert extreme.value == pytest.approx(1.122772146092776e25)
        assert sum(b.timestamp < a.timestamp for a, b in zip(
            records, records[1:]
        )) == 156


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), -1.0])
def test_legacy_live_invalid_values(value: float) -> None:
    packet = bytearray(20)
    struct.pack_into("<f", packet, 8, value)
    assert decode_live_pm_value(bytes(packet)) is None


def test_inverted_timestamp_bounds() -> None:
    with pytest.raises(ValueError, match="ts_lo"):
        parse_history_records(b"", ts_lo=10, ts_hi=9)


def test_history_preserves_unverified_nonfinite_value() -> None:
    # Do not discard raw candidate values based on unproven channel mappings.
    raw = struct.pack("<BIf", 3, 1794226927, float("nan"))
    records = parse_history_records(raw, ts_lo=1794226927, ts_hi=1794226927)
    assert len(records) == 1
    assert math.isnan(records[0].value)
    assert records[0].offset == 0


def test_overlapping_headers_keep_last_complete_candidate() -> None:
    # Two valid zero-timestamp headers start one byte apart. The original
    # heuristic drops the earlier candidate, not both or the later one.
    data = bytes(10)
    records = parse_history_records(data, ts_lo=0, ts_hi=0)
    assert len(records) == 1
    assert records[0].offset == 1
    assert records[0].record_type == 0
    assert records[0].timestamp == 0
    assert records[0].value == 0.0
    assert records[0].extra == b""
