"""Tests for CLI entry point."""

import contextlib
import sys
from unittest.mock import AsyncMock, patch

from flow_bt.__main__ import main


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
            "MockClient", (), {
                "connect": AsyncMock(),
                "start_stream": AsyncMock(),
                "disconnect": AsyncMock()
            }
        )()
        mock_client.return_value = mock_client_instance

        # Should not raise
        with contextlib.suppress(SystemExit):
            main()