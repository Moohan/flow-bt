"""Tests for Flow2Client."""

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from flow_bt import AuthenticationError, Flow2Error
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

@pytest.mark.asyncio
async def test_failed_auth_cleanup_preserves_original_error(
    client: Flow2Client,
) -> None:
    with patch("flow_bt.client.BleakClient") as mock_bleak:
        transport = AsyncMock()
        mock_bleak.return_value = transport
        transport.is_connected = True
        transport.write_gatt_char.side_effect = RuntimeError("AUTH failed")
        transport.disconnect.side_effect = RuntimeError("cleanup failed")
        with pytest.raises(AuthWriteError, match="AUTH failed"):
            await client.connect()

    assert client.client is transport
    assert not client._subscribed


@pytest.mark.asyncio
async def test_start_stream_twice_uses_one_keep_alive(client: Flow2Client) -> None:
    with patch("flow_bt.client.BleakClient") as mock_bleak:
        transport = AsyncMock()
        mock_bleak.return_value = transport
        transport.is_connected = True
        await client.connect()
        try:
            await client.start_stream(lambda m, p: None)
            task = client._keep_alive_task
            await client.start_stream(lambda m, p: None)
            assert task is not None
            assert client._keep_alive_task is task
            await client.stop_stream()
            assert not client._subscribed
            assert client._keep_alive_task is None
            await client.start_stream(lambda m, p: None)
            assert transport.start_notify.await_count == 4
        finally:
            await client.disconnect()


@pytest.mark.asyncio
async def test_cancelled_connect_cleans_up(client: Flow2Client) -> None:
    with patch("flow_bt.client.BleakClient") as mock_bleak:
        transport = AsyncMock()
        mock_bleak.return_value = transport
        transport.is_connected = True
        transport.start_notify.side_effect = asyncio.CancelledError

        async def disconnect() -> None:
            transport.is_connected = False

        transport.disconnect.side_effect = disconnect
        with pytest.raises(asyncio.CancelledError):
            await client.connect()
        transport.disconnect.assert_awaited_once()
        assert client.client is None
        assert not client._subscribed


@pytest.mark.asyncio
async def test_concurrent_starts_and_reconnect(client: Flow2Client) -> None:
    with patch("flow_bt.client.BleakClient") as mock_bleak:
        transport = AsyncMock()
        mock_bleak.return_value = transport
        transport.is_connected = True
        await client.connect()
        try:
            await asyncio.gather(
                client.start_stream(lambda m, p: None),
                client.start_stream(lambda m, p: None),
            )
            assert client._keep_alive_task is not None
            await client.stop_stream()
            await client.connect()
            assert client._subscribed
            assert transport.start_notify.await_count == 4
        finally:
            await client.disconnect()


@pytest.mark.asyncio
async def test_failed_unsubscribe_is_not_duplicated(client: Flow2Client) -> None:
    with patch("flow_bt.client.BleakClient") as mock_bleak:
        transport = AsyncMock()
        mock_bleak.return_value = transport
        transport.is_connected = True
        await client.connect()
        await client.start_stream(lambda m, p: None)
        transport.stop_notify.side_effect = RuntimeError("unsubscribe failed")
        await client.stop_stream()
        assert client._subscribed
        await client.start_stream(lambda m, p: None)
        assert transport.start_notify.await_count == 2
        transport.stop_notify.side_effect = None
        await client.disconnect()


@pytest.mark.asyncio
async def test_failed_start_rolls_back_subscriptions(client: Flow2Client) -> None:
    with patch("flow_bt.client.BleakClient") as mock_bleak:
        transport = AsyncMock()
        mock_bleak.return_value = transport
        transport.is_connected = True
        await client.connect()
        transport.write_gatt_char.side_effect = RuntimeError("activation failed")
        with pytest.raises(RuntimeError, match="activation failed"):
            await client.start_stream(lambda m, p: None)
        assert client._data_callback is None
        assert not client._subscribed
        assert not client.is_streaming
        assert transport.stop_notify.await_count == 2
        await client.disconnect()


@pytest.mark.asyncio
async def test_context_manager_disconnects_on_body_error(client: Flow2Client) -> None:
    with patch("flow_bt.client.BleakClient") as mock_bleak:
        transport = AsyncMock()
        mock_bleak.return_value = transport
        transport.is_connected = True
        transport.disconnect.side_effect = RuntimeError("cleanup failed")
        with pytest.raises(ValueError, match="body error"):
            async with client as connected:
                assert connected is client
                assert client.is_connected
                raise ValueError("body error")
        transport.disconnect.assert_awaited_once()
        assert not client.is_connected


@pytest.mark.asyncio
@pytest.mark.parametrize("payload,expected", [
    (b"\x00", 0), (b"\x64", 100), (b"", None),
    (b"\x65", None), (b"\x14\x00", None),
])
async def test_battery_payload_validation(
    client: Flow2Client, payload: bytes, expected: int | None
) -> None:
    with patch("flow_bt.client.BleakClient") as mock_bleak:
        transport = AsyncMock()
        mock_bleak.return_value = transport
        transport.is_connected = True
        transport.read_gatt_char.return_value = bytearray(payload)
        async with client:
            assert await client.read_battery() == expected


@pytest.mark.asyncio
async def test_reconnect_discards_stale_stream(client: Flow2Client) -> None:
    with patch("flow_bt.client.BleakClient") as mock_bleak:
        old, new = AsyncMock(), AsyncMock()
        mock_bleak.side_effect = [old, new]
        old.is_connected = new.is_connected = True
        await client.connect()
        await client.start_stream(lambda m, p: None)
        task = client._keep_alive_task
        old.is_connected = False
        assert not client.is_connected
        await client.connect()
        try:
            assert task is not None and task.done()
            assert not client.is_streaming
            assert client._data_callback is None
            assert client.client is new
            assert client.is_connected
        finally:
            await client.disconnect()


def test_public_error_hierarchy() -> None:
    assert issubclass(AuthWriteError, AuthenticationError)
    assert issubclass(AuthWriteError, Flow2ConnectionError)
    assert issubclass(NotConnectedError, Flow2Error)
