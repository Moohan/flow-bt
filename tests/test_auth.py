"""Tests for the time-payload AUTH value builder (research R13 model).

The AUTH payload is 8 bytes: unix seconds (uint32 LE, bytes 0-3) plus
milliseconds since UTC midnight (uint32 LE, bytes 4-7), derived from the same
clock sample so that ``ms_today // 1000 == unix_seconds % 86400`` holds.
See docs/research/auth-value-structure.md and docs/handoffs/R13.md.
"""

import struct

from flow_bt.constants import AUTH_KEY, build_auth_payload


class TestBuildAuthPayload:
    def test_returns_exactly_8_bytes(self) -> None:
        """The AUTH payload is always 8 bytes, for any input timestamp."""
        assert len(build_auth_payload(0)) == 8
        assert len(build_auth_payload(1794481341)) == 8
        assert len(build_auth_payload(2**32 - 1)) == 8

    def test_known_vector_matches_r13_v1_hardware(self) -> None:
        """Known vector from the R13 V1 positive control run.

        The device log recorded unix=1794481341 (2026-11-12T11:02:21Z),
        ms-today=39741000, payload `bd 9c f5 6a 48 66 5e 02`.
        """
        assert build_auth_payload(1794481341) == bytes.fromhex("bd9cf56a48665e02")

    def test_fields_are_little_endian(self) -> None:
        """Both uint32 fields are little-endian at their documented offsets."""
        payload = build_auth_payload(1794481341)
        unix_seconds = struct.unpack_from("<I", payload, 0)[0]
        ms_today = struct.unpack_from("<I", payload, 4)[0]
        assert unix_seconds == 1794481341
        # 11 h 02 m 21 s = 39 741 s -> 39 741 000 ms
        assert ms_today == 39_741_000

    def test_ms_field_derivation_matches_formula(self) -> None:
        """ms_today == int((unix_seconds % 86400) * 1000) byte-for-byte."""
        for unix_seconds in (0, 1, 86399, 86400, 1794481341, 2**32 - 1):
            payload = build_auth_payload(unix_seconds)
            ms_today = struct.unpack_from("<I", payload, 4)[0]
            assert ms_today == int((unix_seconds % 86400) * 1000)
            assert payload[:4] == struct.pack("<I", unix_seconds)
            assert payload[4:] == struct.pack("<I", ms_today)

    def test_invariant_holds_across_timestamps(self) -> None:
        """ms_today // 1000 == unix_seconds % 86400 for a spread of inputs."""
        for unix_seconds in (0, 1, 45, 86399, 86400, 86401, 1794481341, 1794481342):
            payload = build_auth_payload(unix_seconds)
            ms_today = struct.unpack_from("<I", payload, 4)[0]
            embedded_unix = struct.unpack_from("<I", payload, 0)[0]
            assert embedded_unix == unix_seconds
            assert ms_today // 1000 == unix_seconds % 86400

    def test_just_after_utc_midnight(self) -> None:
        """Boundary case: seconds just after UTC midnight give a small ms field."""
        # 2026-11-12T00:00:05Z
        unix_seconds = 1794441605
        payload = build_auth_payload(unix_seconds)
        ms_today = struct.unpack_from("<I", payload, 4)[0]
        assert unix_seconds % 86400 == 5
        assert ms_today == 5000
        assert ms_today // 1000 == unix_seconds % 86400

    def test_midnight_exact(self) -> None:
        """Exactly UTC midnight: ms field is zero and invariant trivially holds."""
        # 2026-11-12T00:00:00Z
        unix_seconds = 1794441600
        payload = build_auth_payload(unix_seconds)
        ms_today = struct.unpack_from("<I", payload, 4)[0]
        assert ms_today == 0
        assert ms_today // 1000 == unix_seconds % 86400


def test_auth_key_constant_still_defined() -> None:
    """AUTH_KEY remains defined (deprecated) but is no longer written by the client."""
    assert bytes([0xA5, 0x97, 0x14, 0x69, 0x30, 0xB0, 0x13, 0x03]) == AUTH_KEY
    assert len(AUTH_KEY) == 8