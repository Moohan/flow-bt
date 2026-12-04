"""Tests for CLI entry point."""

import asyncio
import contextlib
import json
import sys
import struct
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from bleak import BleakError

from flow_bt.__main__ import (
    _write_csv, _write_history_atomic, _write_json, main, read_history, read_live,
)
from flow_bt.exceptions import Flow2ConnectionError
from flow_bt.history import HistoryDownload, HistoryTermination
from flow_bt.protocol import HistoryRecord


def _make_records() -> list[HistoryRecord]:
    return [
        HistoryRecord(
            record_type=0x03,
            timestamp=0x6AF1BAEF,
            value=2.0,
            extra=b"\x03\x03\x00\x00",
            offset=0,
        ),
        HistoryRecord(
            record_type=0x02,
            timestamp=0x6AF1C323,
            value=215.0,
            extra=b"",
            offset=13,
        ),
    ]


def test_write_csv(tmp_path: Path) -> None:
    """CSV writer produces correct header and rows."""
    out = tmp_path / "out.csv"
    records = _make_records()
    _write_csv(records, out)

    text = out.read_text(encoding="utf-8")
    lines = text.strip().splitlines()
    assert lines[0] == "offset,record_type,timestamp,timestamp_iso,value,extra_hex"
    assert len(lines) == 3  # header + 2 rows

    # Row 1
    assert "0x03" in lines[1]
    assert "1794226927" in lines[1]  # 0x6af1baef
    assert "2.000000" in lines[1]
    assert "03030000" in lines[1]

    # Row 2
    assert "0x02" in lines[2]
    assert "1794229027" in lines[2]  # 0x6af1c323
    assert "215.000000" in lines[2]
    assert lines[2].endswith(",")  # empty extra_hex -> trailing comma


def test_write_json(tmp_path: Path) -> None:
    """JSON writer produces correct structure."""
    out = tmp_path / "out.json"
    records = _make_records()
    _write_json(records, out)

    data = json.loads(out.read_text(encoding="utf-8"))
    assert len(data) == 2
    assert data[0]["record_type"] == 3
    assert data[0]["record_type_hex"] == "0x03"
    assert data[0]["timestamp"] == 0x6AF1BAEF
    assert data[0]["value"] == 2.0
    assert data[0]["extra_hex"] == "03030000"
    assert data[1]["record_type"] == 2
    assert data[1]["value"] == 215.0
    assert data[1]["extra_hex"] == ""


def test_main_history_command() -> None:
    """Test history command does not crash with a mocked client."""
    with patch.object(
        sys, "argv", ["flow-bt", "history", "AA:BB:CC:DD:EE:FF", "--out", "out.csv"]
    ), patch("flow_bt.__main__.Flow2Client") as mock_client:
        mock_client_instance = type(
            "MockClient",
            (),
            {
                "connect": AsyncMock(),
                "start_stream": AsyncMock(),
                "fetch_history": AsyncMock(return_value=HistoryDownload(
                    b"", HistoryTermination.SILENCE
                )),
                "disconnect": AsyncMock(),
            },
        )()
        mock_client.return_value = mock_client_instance

        # Should not raise (device won't respond, but connection attempt is mocked)
        with contextlib.suppress(SystemExit):
            main()


def test_main_no_args() -> None:
    """Test main with no arguments prints help."""
    with patch.object(sys, "argv", ["flow-bt"]), contextlib.suppress(SystemExit):
        main()


def test_main_discover_command() -> None:
    """Test main with discover command."""
    with patch.object(sys, "argv", ["flow-bt", "discover"]), patch(
        "flow_bt.__main__.BleakScanner"
    ) as mock_bleak_scanner:
        mock_bleak_scanner.discover = AsyncMock(return_value=[])

        # Should not raise
        with contextlib.suppress(SystemExit):
            main()


def test_main_read_command() -> None:
    """Test main with read command - just check it doesn't crash."""
    with patch.object(
        sys, "argv", ["flow-bt", "read", "AA:BB:CC:DD:EE:FF", "--duration", "0"]
    ), patch("flow_bt.__main__.Flow2Client") as mock_client, patch(
        "flow_bt.__main__.asyncio.sleep"
    ):
        mock_client_instance = type(
            "MockClient",
            (),
            {
                "connect": AsyncMock(),
                "start_stream": AsyncMock(),
                "disconnect": AsyncMock(),
            },
        )()
        mock_client.return_value = mock_client_instance

        # Should not raise
        with contextlib.suppress(SystemExit):
            main()


def test_main_discover_uses_default_timeout() -> None:
    """discover scans for 20 s by default (advertising is intermittent)."""
    with patch.object(sys, "argv", ["flow-bt", "discover"]), patch(
        "flow_bt.__main__.BleakScanner"
    ) as mock_bleak_scanner:
        mock_bleak_scanner.discover = AsyncMock(return_value=[])

        with contextlib.suppress(SystemExit):
            main()

        mock_bleak_scanner.discover.assert_called_once_with(timeout=20.0)


def test_main_discover_passes_custom_timeout() -> None:
    """discover forwards --timeout to BleakScanner.discover."""
    with patch.object(sys, "argv", ["flow-bt", "discover", "--timeout", "30"]), patch(
        "flow_bt.__main__.BleakScanner"
    ) as mock_bleak_scanner:
        mock_bleak_scanner.discover = AsyncMock(return_value=[])

        with contextlib.suppress(SystemExit):
            main()

        mock_bleak_scanner.discover.assert_called_once_with(timeout=30.0)


def test_main_history_connection_error_exits_one() -> None:
    """history prints a one-line error and exits 1 when the connection fails."""
    with patch.object(
        sys,
        "argv",
        ["flow-bt", "history", "AA:BB:CC:DD:EE:FF", "--out", "out.csv"],
    ), patch("flow_bt.__main__.Flow2Client") as mock_client:
        mock_client.return_value.connect = AsyncMock(
            side_effect=Flow2ConnectionError("device not found")
        )

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 1


def test_main_history_bleak_error_exits_one() -> None:
    """history exits 1 (no traceback) on a bleak.BleakError."""
    with patch.object(
        sys,
        "argv",
        ["flow-bt", "history", "AA:BB:CC:DD:EE:FF", "--out", "out.csv"],
    ), patch("flow_bt.__main__.Flow2Client") as mock_client:
        mock_client.return_value.connect = AsyncMock(
            side_effect=BleakError("adapter off")
        )

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 1


def test_main_history_unwritable_output_fails_fast() -> None:
    """history validates the output path is writable before connecting."""
    with patch.object(
        sys,
        "argv",
        [
            "flow-bt",
            "history",
            "AA:BB:CC:DD:EE:FF",
            "--out",
            "/nonexistent-dir/out.csv",
        ],
    ), patch("flow_bt.__main__.Flow2Client") as mock_client:
        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 1
        mock_client.assert_not_called()


def test_main_read_keyboard_interrupt_exits_130() -> None:
    """Ctrl+C during read disconnects cleanly and exits 130."""
    with patch.object(
        sys,
        "argv",
        ["flow-bt", "read", "AA:BB:CC:DD:EE:FF", "--duration", "0"],
    ), patch("flow_bt.__main__.Flow2Client") as mock_client, patch(
        "flow_bt.__main__.asyncio.sleep", side_effect=KeyboardInterrupt
    ):
        mock_client_instance = type(
            "MockClient",
            (),
            {
                "connect": AsyncMock(),
                "start_stream": AsyncMock(),
                "disconnect": AsyncMock(),
            },
        )()
        mock_client.return_value = mock_client_instance

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 130
        mock_client_instance.disconnect.assert_called_once()

@pytest.mark.asyncio
async def test_read_cancellation_disconnects() -> None:
    with patch("flow_bt.__main__.Flow2Client") as mock_client:
        transport = mock_client.return_value
        transport.connect = AsyncMock()
        transport.start_stream = AsyncMock(side_effect=asyncio.CancelledError)
        transport.disconnect = AsyncMock()

        with pytest.raises(asyncio.CancelledError):
            await read_live("AA:BB:CC:DD:EE:FF", 10)

        transport.disconnect.assert_awaited_once()


@pytest.mark.asyncio
async def test_partial_history_requires_opt_in(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    path.write_text("old", encoding="utf-8")
    raw = struct.pack("<BIf", 3, 1794226927, 2.0)
    with patch("flow_bt.__main__.Flow2Client") as mock_client:
        transport = mock_client.return_value
        transport.connect = AsyncMock()
        transport.start_stream = AsyncMock()
        transport.disconnect = AsyncMock()
        transport.fetch_history = AsyncMock(
            return_value=HistoryDownload(raw, HistoryTermination.DEADLINE)
        )
        with pytest.raises(SystemExit) as exc:
            await read_history("device", str(path))
        assert exc.value.code == 1
        assert path.read_text(encoding="utf-8") == "old"
        await read_history("device", str(path), allow_partial=True)
    assert json.loads(path.read_text(encoding="utf-8"))[0]["value"] == 2.0


def test_atomic_export_preserves_destination_on_failure(tmp_path: Path) -> None:
    path = tmp_path / "history.csv"
    path.write_text("old", encoding="utf-8")
    with patch(
        "flow_bt.__main__._write_csv", side_effect=OSError("disk full")
    ), pytest.raises(OSError, match="disk full"):
        _write_history_atomic(_make_records(), path)
    assert path.read_text(encoding="utf-8") == "old"
    assert list(tmp_path.iterdir()) == [path]


def test_export_nonfinite_values(tmp_path: Path) -> None:
    record = HistoryRecord(3, 1794226927, float("nan"), b"", 0)
    json_path = tmp_path / "history.json"
    csv_path = tmp_path / "history.csv"
    _write_history_atomic([record], json_path)
    _write_history_atomic([record], csv_path)
    assert json.loads(json_path.read_text(encoding="utf-8"))[0]["value"] is None
    assert ",," in csv_path.read_text(encoding="utf-8").splitlines()[1]


@pytest.mark.parametrize("args", [
    ["discover", "--timeout", "nan"],
    ["discover", "--timeout", "0"],
    ["read", "device", "--duration", "-1"],
])
def test_invalid_cli_duration(args: list[str]) -> None:
    with patch.object(sys, "argv", ["flow-bt", *args]), pytest.raises(
        SystemExit
    ) as exc:
        main()
    assert exc.value.code == 2
