"""Hardware-free checks of research utilities and their evidence."""

from __future__ import annotations

import io
import json
import struct
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from research.audit_history import command_inventory
from research.auth_timestamp_rederivation import decode, verify_table
from flow_bt.constants import (
    CMD_ACTIVATE, CMD_FETCH_HISTORY, CMD_STATUS_PREAMBLE,
    UUID_AUTH, UUID_COMMAND, UUID_DATA,
)
from research.capture_analysis import btsnoop_packets, decode_att, events, write_fixture
from research.probe import Capture, probe


def test_auth_table_is_reproducible() -> None:
    assert verify_table() == (18, 18, 0)
    with pytest.raises(ValueError, match="eight"):
        decode(b"short")


def test_command_inventory_does_not_treat_bare_six_as_cursor() -> None:
    counts, params = command_inventory([b"\x06", b"\x06\x01\x02\x03\x04", b"\x02"])
    assert counts == {"06": 1, "06 + 4 bytes": 1, "02": 1}
    assert params == [0x04030201]


def _acl(value: bytes, connection: int = 65, opcode: int = 0x1B) -> bytes:
    att = struct.pack("<BH", opcode, 0x28) + value
    l2cap = struct.pack("<HH", len(att), 4) + att
    return b"\x02" + struct.pack("<HH", connection | 0x2000, len(l2cap)) + l2cap


def _record(packet: bytes, timestamp: int, original: int | None = None) -> bytes:
    return struct.pack(">IIIIQ", original or len(packet), len(packet), 0, 0,
                       timestamp) + packet


def test_btsnoop_filters_connection_and_keeps_partial_flag() -> None:
    first = _acl(b"abc")
    other = _acl(b"unrelated", connection=66)
    header = b"btsnoop\x00" + bytes(8)
    capture = (header + _record(first, 100) + _record(other, 110)
               + _record(first[:-1], 120, len(first)))
    result = events(capture, offset=16, prefixed=False, connection=65)
    assert [(e.timestamp_us, e.payload, e.complete) for e in result] == [
        (0, b"abc", True), (20, b"ab", False),
    ]


def test_prefixed_capture_and_truncated_record() -> None:
    packet = _acl(b"x")
    header = b"btsnoop\x00" + bytes(4)
    capture = header + _record(struct.pack(">I", 123) + packet, 0)
    result = events(capture, offset=12, prefixed=True, connection=65)
    assert len(result) == 1 and result[0].complete
    with pytest.raises(ValueError, match="Invalid record length"):
        list(btsnoop_packets(capture[:-1], offset=12, prefixed=True))


def test_acl_continuation_is_not_decoded_as_att() -> None:
    packet = bytearray(_acl(b"x"))
    struct.pack_into("<H", packet, 1, 65 | 0x1000)
    assert decode_att(0, bytes(packet), True) is None


def test_fixture_export_is_exclusive_and_keeps_only_complete_data(
    tmp_path: Path,
) -> None:
    header = b"btsnoop\x00" + bytes(8)
    packet = _acl(b"abc")
    selected = events(
        header + _record(packet, 1) + _record(packet[:-1], 2, len(packet)),
        offset=16, prefixed=False, connection=65,
    )
    path = tmp_path / "capture.hex"
    with patch("research.capture_analysis.CAPTURES", tmp_path):
        write_fixture(path, selected, 0x28, 0x25)
        assert "[+0.000000] 3 61 62 63" in path.read_text(encoding="utf-8")
        assert "[+0.000001]" not in path.read_text(encoding="utf-8")
        with pytest.raises(FileExistsError):
            write_fixture(path, selected, 0x28, 0x25)


@pytest.mark.asyncio
async def test_probe_preserves_sequence_and_channel_identity() -> None:
    transport = MagicMock()
    transport.services = []
    transport.mtu_size = 247
    transport.start_notify = AsyncMock()
    transport.write_gatt_char = AsyncMock()
    output = io.StringIO()
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=transport)
    context.__aexit__ = AsyncMock(return_value=None)
    with (
        patch("research.probe.BleakScanner.find_device_by_address",
              new=AsyncMock(return_value=MagicMock())),
        patch("research.probe.BleakClient", return_value=context),
    ):
        await probe("placeholder", "history", 0.001, Capture(output),
                    preamble_wait=0.001)
    assert [call.args[0] for call in transport.start_notify.await_args_list] == [
        UUID_DATA, UUID_COMMAND,
    ]
    writes = transport.write_gatt_char.await_args_list
    assert [call.args[0] for call in writes] == [
        UUID_AUTH, UUID_COMMAND, UUID_COMMAND, UUID_COMMAND,
    ]
    assert [call.args[1] for call in writes[1:]] == [
        CMD_ACTIVATE, CMD_STATUS_PREAMBLE, CMD_FETCH_HISTORY,
    ]
    assert all(call.kwargs["response"] for call in writes)
    for call in transport.start_notify.await_args_list:
        call.args[1](None, bytearray(b"x"))
    rows = [json.loads(line) for line in output.getvalue().splitlines()]
    assert [row["channel"] for row in rows if row["kind"] == "notification"] == [
        "DATA", "COMMAND",
    ]
    context.__aexit__.assert_awaited_once()


def test_auth_rejects_incomplete_table(tmp_path: Path) -> None:
    path = tmp_path / "truncated.md"
    path.write_text("| 1 | malformed |\n", encoding="utf-8")
    with pytest.raises(ValueError):
        verify_table(path)


def test_reused_connection_requires_separate_intervals() -> None:
    header = b"btsnoop\x00" + bytes(8)
    disconnect = bytes.fromhex("04 05 04 00 41 00 13")
    capture = (header + _record(_acl(b"first"), 100)
               + _record(disconnect, 110) + _record(_acl(b"second"), 120))
    with pytest.raises(ValueError, match="reused"):
        events(capture, offset=16, prefixed=False, connection=65)
    selected = events(capture, offset=16, prefixed=False, connection=65,
                      start_us=15, end_us=25)
    assert [event.payload for event in selected] == [b"second"]
