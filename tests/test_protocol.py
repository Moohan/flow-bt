"""Tests for protocol utilities."""

import struct

from flow_bt.protocol import decode_live_pm_value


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