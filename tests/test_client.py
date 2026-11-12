"""Tests for Flow2Client."""

from unittest.mock import AsyncMock, patch

import pytest

from flow_bt.client import Flow2Client
from flow_bt.exceptions import AuthWriteError, Flow2ConnectionError, NotConnectedError


@pytest.fixture
def client() -> Flow2Client:
    """Create a Flow2Client instance for testing."""
    return Flow2Client("CC:BB:AA:EE:22:11")


def test_client_init(client: Flow2Client) -> None:
    """Test client initialization."""
    assert client.address == "CC:BB:AA:EE:22:11"
    assert client.client is None
    assert client.is_streaming is False


@pytest.mark.asyncio
async def test_read_battery_not_connected(client: Flow2Client) -> None:
    """Test read_battery raises NotConnectedError when not connected."""
    with pytest.raises(NotConnectedError):
        await client.read_battery()


@pytest.mark.asyncio
async def test_start_stream_not_connected(client: Flow2Client) -> None:
    """Test start_stream raises NotConnectedError when not connected."""
    with pytest.raises(NotConnectedError):
        await client.start_stream(lambda m, p: None)


@pytest.mark.asyncio
async def test_fetch_history_not_connected(client: Flow2Client) -> None:
    """Test fetch_history raises NotConnectedError when not connected."""
    with pytest.raises(NotConnectedError):
        await client.fetch_history()


@pytest.mark.asyncio
async def test_connect_failure(client: Flow2Client) -> None:
    """Test connect raises ConnectionError on failure."""
    with patch("flow_bt.client.BleakClient") as mock_bleak:
        mock_instance = AsyncMock()
        mock_bleak.return_value = mock_instance
        mock_instance.connect.side_effect = Exception("Bluetooth down")

        with pytest.raises(Flow2ConnectionError, match="Could not connect"):
            await client.connect()


@pytest.mark.asyncio
async def test_connect_auth_write_failure_raises_auth_write_error(
    client: Flow2Client,
) -> None:
    """A failed AUTH write raises AuthWriteError (a Flow2ConnectionError).

    The old string-matching handler ("if 'Authentication' in str(e)") never
    fired meaningfully; an AUTH-write failure now maps directly.
    """
    with patch("flow_bt.client.BleakClient") as mock_bleak:
        mock_instance = AsyncMock()
        mock_bleak.return_value = mock_instance
        mock_instance.connect = AsyncMock()
        mock_instance.start_notify = AsyncMock()
        mock_instance.is_connected = True
        # The AUTH write is the first write after the subscriptions.
        mock_instance.write_gatt_char = AsyncMock(side_effect=Exception("ATT error"))

        with pytest.raises(AuthWriteError, match="Failed to write AUTH payload"):
            await client.connect()


@pytest.mark.asyncio
async def test_stop_stream_when_not_streaming(client: Flow2Client) -> None:
    """Test stop_stream does nothing when not streaming."""
    # Should not raise any exception
    await client.stop_stream()


@pytest.mark.asyncio
async def test_disconnect_when_not_connected(client: Flow2Client) -> None:
    """Test disconnect handles case when not connected."""
    # Should not raise any exception
    await client.disconnect()