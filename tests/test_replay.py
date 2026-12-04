"""Tests for the replay backend and fixture loader.

All tests run without Bluetooth hardware by driving
:class:`flow_bt.client.Flow2Client` through
:class:`tests.replay.bleak_replay.ReplayBleakClient`, which stands in for
:class:`bleak.BleakClient`.
"""

from __future__ import annotations

import asyncio
import struct
import time
from pathlib import Path
from collections.abc import Callable
from unittest.mock import patch

import pytest

from flow_bt.client import Flow2Client
from flow_bt.history import HistoryTermination
from flow_bt.constants import (
    build_auth_payload,
    CMD_FETCH_HISTORY,
    LIVE_DATA_PACKET_SIZE,
    UUID_AUTH,
    UUID_COMMAND,
    UUID_DATA,
)
from flow_bt.protocol import decode_live_pm_value
from tests.replay.bleak_replay import ReplayBleakClient
from tests.replay.fixture_loader import FixtureData, load_fixture

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _fixture(name: str) -> Path:
    return FIXTURES_DIR / name


# ---------------------------------------------------------------------------
# Fixture loader tests
# ---------------------------------------------------------------------------


def test_load_fixture_synthetic_has_two_notifications() -> None:
    """The synthetic fixture contains exactly two live DATA notifications."""
    data: FixtureData = load_fixture(_fixture("synthetic_live.hex"))
    assert data.total_notifications == 2
    assert len(data.notifications) == 2
    assert data.notifications[0].size == LIVE_DATA_PACKET_SIZE
    assert data.notifications[1].size == LIVE_DATA_PACKET_SIZE


def test_load_fixture_synthetic_pm_values() -> None:
    """Synthetic notification payloads decode to the expected PM2.5 values."""
    data: FixtureData = load_fixture(_fixture("synthetic_live.hex"))

    pm0 = decode_live_pm_value(data.notifications[0].data)
    pm1 = decode_live_pm_value(data.notifications[1].data)

    assert pm0 is not None
    assert abs(pm0 - 12.5) < 0.001
    assert pm1 is not None
    assert abs(pm1 - 25.3) < 0.01


def test_load_fixture_research_fixtures_have_zero_notifications() -> None:
    """Existing research captures yield zero notifications (no DATA on hardware)."""
    for name in (
        "gatt_table.hex",
        "live_20261105_142516Z.hex",
        "live_20261105_142628Z.hex",
        "history_20261105_144752Z.hex",
    ):
        data: FixtureData = load_fixture(_fixture(name))
        assert data.total_notifications == 0, f"{name} should have 0 notifications"
        assert len(data.notifications) == 0


def test_load_fixture_history_command_write() -> None:
    """The history fixture records the FETCH_HISTORY command write."""
    data: FixtureData = load_fixture(_fixture("history_20261105_144752Z.hex"))
    assert len(data.command_writes) == 1
    assert data.command_writes[0].data == bytes.fromhex("010500")


def test_load_fixture_gatt_lines() -> None:
    """The GATT dump fixture parses service/characteristic lines."""
    data: FixtureData = load_fixture(_fixture("gatt_table.hex"))
    assert any("30390102" in line for line in data.gatt_lines)
    assert any("30390201" in line for line in data.gatt_lines)


def test_load_fixture_file_not_found() -> None:
    """Loading a missing fixture raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        load_fixture(_fixture("does_not_exist.hex"))


def test_load_fixture_overnight_live_decodes_twelve_readings() -> None:
    """The overnight live fixture (Experiment A) captures 12 real 7-byte live
    readings on the COMMAND indication channel, each decoding to a PM2.5 value.

    This locks in the live-parser side of C3 against recorded hardware data:
    every notification matches ``01 02 00 XX XX 00 00`` and decodes via
    :func:`flow_bt.protocol.decode_live_pm_value`.  No MAC is stored in the
    fixture.
    """
    data: FixtureData = load_fixture(_fixture("live_overnight_20261109_172036Z.hex"))
    assert data.total_notifications == 12
    assert len(data.notifications) == 12
    pm_values: list[float] = []
    for n in data.notifications:
        pm = decode_live_pm_value(n.data)
        assert pm is not None, f"{n.data.hex(' ')} did not decode as a live packet"
        pm_values.append(pm)
    # Readings cluster around ~45 ug/m3 (45.312 then 45.504 on the night of
    # 2026-11-09); assert the band rather than exact values.
    assert all(45.0 < pm < 46.0 for pm in pm_values), pm_values


# ---------------------------------------------------------------------------
# ReplayBleakClient tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_replay_connect_disconnect() -> None:
    """Replay client connects and disconnects cleanly."""
    client = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    assert not client.is_connected

    await client.connect()
    assert client.is_connected

    await client.disconnect()
    assert not client.is_connected


@pytest.mark.asyncio
async def test_replay_start_notify_before_connect_raises() -> None:
    """start_notify before connect raises RuntimeError."""
    client = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    with pytest.raises(RuntimeError, match="not connected"):
        await client.start_notify(1, lambda sender, data: None)


@pytest.mark.asyncio
async def test_replay_delivers_preloaded_notifications() -> None:
    """Pre-loaded notifications are delivered to the start_notify callback."""
    received: list[bytes] = []
    pkt = struct.pack("<f", 12.5)
    payload = b"\x00" * 8 + pkt + b"\x00" * 8

    client = ReplayBleakClient("AA:BB:CC:DD:EE:FF", notifications=[payload])
    await client.connect()

    def cb(sender: int | str, data: bytearray) -> None:
        received.append(bytes(data))

    await client.start_notify(1, cb)

    await asyncio.sleep(0.2)

    await client.disconnect()
    assert len(received) == 1
    assert received[0] == payload


@pytest.mark.asyncio
async def test_replay_inject_notification() -> None:
    """inject_notification pushes a payload into the delivery queue."""
    received: list[bytes] = []
    client = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    await client.connect()

    def cb(sender: int | str, data: bytearray) -> None:
        received.append(bytes(data))

    await client.start_notify(1, cb)

    test_payload = b"\x01\x02\x03\x04"
    client.inject_notification(test_payload)
    await asyncio.sleep(0.2)

    await client.disconnect()
    assert received == [test_payload]


@pytest.mark.asyncio
async def test_replay_records_writes() -> None:
    """write_gatt_char records every write for later assertion."""
    client = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    await client.connect()

    await client.write_gatt_char(43, b"\xa5\x97\x14\x69\x30\xb0\x13\x03", response=True)
    await client.write_gatt_char(36, b"\x01\x05\x00", response=True)

    await client.disconnect()

    assert len(client.writes) == 2
    assert client.writes[0] == (43, b"\xa5\x97\x14\x69\x30\xb0\x13\x03", True)
    assert client.writes[1] == (36, b"\x01\x05\x00", True)


@pytest.mark.asyncio
async def test_replay_stop_notify_cancels_delivery() -> None:
    """stop_notify stops further notification delivery."""
    received: list[bytes] = []
    client = ReplayBleakClient("AA:BB:CC:DD:EE:FF", notifications=[b"\x00" * 20])
    await client.connect()

    def cb(sender: int | str, data: bytearray) -> None:
        received.append(bytes(data))

    await client.start_notify(1, cb)
    await asyncio.sleep(0.2)

    await client.stop_notify(1)
    client.inject_notification(b"\xff" * 20)
    await asyncio.sleep(0.2)

    await client.disconnect()
    assert received == [b"\x00" * 20]


# ---------------------------------------------------------------------------
# Flow2Client + ReplayBleakClient integration tests
# ---------------------------------------------------------------------------


async def _run_client_with_replay(
    notifications: list[bytes],
    on_data: Callable[[str, object], None],
) -> ReplayBleakClient:
    """Helper: connect Flow2Client to ReplayBleakClient and start streaming."""
    replay = ReplayBleakClient(
        "AA:BB:CC:DD:EE:FF", notifications=notifications
    )
    client = Flow2Client("AA:BB:CC:DD:EE:FF")

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(on_data)

    return replay


@pytest.mark.asyncio
async def test_flow2client_live_stream_decodes_pm25() -> None:
    """Flow2Client decodes PM2.5 from live packets delivered via the replay backend.

    """
    received: list[tuple[str, float]] = []

    def on_data(msg_type: str, payload: object) -> None:
        if msg_type == "live":
            received.append((msg_type, payload))  # type: ignore[arg-type]

    pkt = struct.pack("<f", 12.5)
    payload = b"\x00" * 8 + pkt + b"\x00" * 8
    replay = await _run_client_with_replay([payload], on_data)

    await asyncio.sleep(0.2)
    await replay.disconnect()

    assert received == [("live", 12.5)]


@pytest.mark.asyncio
async def test_flow2client_history_routes_raw_bytes() -> None:
    """Flow2Client routes oversized (history) packets as raw bytes via the callback."""
    received: list[tuple[str, bytes]] = []

    def on_data(msg_type: str, payload: object) -> None:
        if msg_type == "history":
            received.append((msg_type, payload))  # type: ignore[arg-type]

    history_payload = b"\x00" * 40
    replay = await _run_client_with_replay([history_payload], on_data)

    await asyncio.sleep(0.2)
    await replay.disconnect()

    assert len(received) == 1
    assert received[0][0] == "history"
    assert received[0][1] == history_payload


@pytest.mark.asyncio
async def test_flow2client_fetch_history_writes_command() -> None:
    """fetch_history writes CMD_FETCH_HISTORY to the COMMAND characteristic."""
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    client = Flow2Client("AA:BB:CC:DD:EE:FF")

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.fetch_history()

    await replay.disconnect()

    cmd_writes = [w for w in replay.writes if w[0] == UUID_COMMAND]
    assert any(w[1] == CMD_FETCH_HISTORY for w in cmd_writes)


@pytest.mark.asyncio
async def test_flow2client_replay_auth_time_payload_written() -> None:
    """A fresh time-payload AUTH value replaces the static AUTH_KEY on connect.

    The payload is written to AUTH as a Write Request (response=True): 8 bytes
    whose two uint32 LE fields (unix seconds, ms since UTC midnight) satisfy
    the time invariant (see docs/research/auth-value-structure.md).
    """
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    client = Flow2Client("AA:BB:CC:DD:EE:FF")

    fixed_now = 1794481341.0  # 2026-11-12T11:02:21Z (R13 V1 clock sample)
    expected_payload = build_auth_payload(1794481341)

    with patch(
        "flow_bt.client.time.time", return_value=fixed_now
    ), patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()

    await replay.disconnect()

    auth_writes = [w for w in replay.writes if w[0] == UUID_AUTH]
    assert len(auth_writes) == 1
    assert auth_writes[0][1] == expected_payload
    assert auth_writes[0][2] is True  # Write Request


@pytest.mark.asyncio
async def test_replay_empty_stream_no_callbacks() -> None:
    """Empty notification stream delivers no callbacks."""
    received: list[object] = []
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF", notifications=[])
    client = Flow2Client("AA:BB:CC:DD:EE:FF")

    def on_data(msg_type: str, payload: object) -> None:
        received.append((msg_type, payload))

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(on_data)

    await asyncio.sleep(0.2)

    await replay.disconnect()
    assert received == []


# ---------------------------------------------------------------------------
# History download tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_fetch_history_writes_010500_trigger() -> None:
    """fetch_history writes 01 05 00 (not the old bare 0x06) to COMMAND.

    The bare 0x06 is never observed on the wire (R10 capture: every 06 write
    carries 4 opaque parameter bytes); the fetch initiator is 01 05 00.
    """
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    client = Flow2Client("AA:BB:CC:DD:EE:FF")

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.fetch_history()

    await replay.disconnect()

    cmd_writes = [w for w in replay.writes if w[0] == UUID_COMMAND]
    assert any(w[1] == CMD_FETCH_HISTORY for w in cmd_writes)
    assert not any(w[1] == bytes([0x06]) for w in cmd_writes)


@pytest.mark.asyncio
async def test_fetch_history_reassembles_r10_history_stream() -> None:
    """End-to-end replay of the real R10 history download.

    The fixture holds 265 DATA notifications / 43,912 bytes captured from a
    genuine history download (research/captures/r10_...; gitignored source),
    preceded by a 01 05 00 COMMAND write. fetch_history must reassemble the
    stream and deliver it whole, and must write CMD_FETCH_HISTORY.
    """
    fd: FixtureData = load_fixture(_fixture("history_r10_20261110_2044Z.hex"))
    assert fd.total_notifications == 265
    assert sum(len(n.data) for n in fd.notifications) == 43912
    assert any(cw.data == CMD_FETCH_HISTORY for cw in fd.command_writes)

    expected = b"".join(n.data for n in fd.notifications)
    received: list[tuple[str, object]] = []

    def on_data(msg_type: str, payload: object) -> None:
        if msg_type == "history":
            received.append((msg_type, payload))

    # Notifications are injected during fetch_history (not pre-loaded) because
    # fetch_history clears the reassembly buffer at start; injecting live lets
    # the buffer accumulate the real stream. Injection starts only after the
    # fetch write is observed, which happens after the buffer clear, so no
    # delivered chunk can be wiped.
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF", notifications=[])
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_timeout = 0.1  # short timeout for test

    async def inject_stream() -> None:
        deadline = time.monotonic() + 5.0
        while not any(
            w[0] == UUID_COMMAND and w[1] == CMD_FETCH_HISTORY
            for w in replay.writes
        ):
            if time.monotonic() > deadline:
                raise AssertionError("fetch write never issued")
            await asyncio.sleep(0.005)
        for n in fd.notifications:
            replay.inject_notification(n.data)
            await asyncio.sleep(0.01)  # pace below the silence timeout

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(on_data)
        result, _ = await asyncio.gather(client.fetch_history(), inject_stream())
        assert result.data == expected
        assert result.termination is HistoryTermination.SILENCE

    await replay.disconnect()

    assert not client._history_buffer  # released after returning immutable data
    assert any(
        p == expected for _, p in received if isinstance(p, bytes)
    ), "reassembled buffer not delivered via callback"
    # Per-chunk callback payloads are the MTU-limited notification bytes
    # (<= 240 bytes each); the final reassembled-buffer delivery is much
    # larger, so length-filter to concatenate only the per-chunk pieces.
    chunks = b"".join(p for _, p in received if isinstance(p, bytes) and len(p) <= 240)
    assert chunks == expected
    cmd_writes = [w for w in replay.writes if w[0] == UUID_COMMAND]
    assert any(w[1] == CMD_FETCH_HISTORY for w in cmd_writes)


@pytest.mark.asyncio
async def test_start_stream_subscribes_to_data_and_command() -> None:
    """start_stream subscribes to both DATA notifications and COMMAND indications."""
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    client = Flow2Client("AA:BB:CC:DD:EE:FF")

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(lambda m, p: None)

    subs = replay.subscriptions
    assert UUID_DATA in subs, f"DATA {UUID_DATA} not in subscriptions {subs}"
    assert UUID_COMMAND in subs, f"COMMAND {UUID_COMMAND} not in subscriptions {subs}"

    await replay.disconnect()


@pytest.mark.asyncio
async def test_unsolicited_history_chunks_are_delivered_not_retained() -> None:
    """Unsolicited notifications are delivered without growing the fetch buffer."""
    chunk1 = b"\x02" * 30   # history-sized (>20 bytes)
    chunk2 = b"\x03" * 25   # history-sized (>20 bytes)

    received: list[tuple[str, bytes]] = []

    def on_data(msg_type: str, payload: object) -> None:
        if msg_type == "history":
            received.append((msg_type, payload))  # type: ignore[arg-type]

    replay = ReplayBleakClient(
        "AA:BB:CC:DD:EE:FF", notifications=[chunk1, chunk2]
    )
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_timeout = 0.1  # short timeout for test

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(on_data)
        # Allow notifications to be pulled from queue and buffered
        await asyncio.sleep(0.5)

    assert not client._history_buffer

    # Immediate per-chunk callbacks were also delivered
    assert len(received) == 2
    assert received[0][1] == chunk1
    assert received[1][1] == chunk2

    await replay.disconnect()


@pytest.mark.asyncio
async def test_fetch_history_delivers_reassembled_data() -> None:
    """fetch_history waits for silence timeout then delivers reassembled data."""
    chunk = b"\x04" * 40  # single history-sized notification

    received: list[tuple[str, bytes]] = []

    def on_data(msg_type: str, payload: object) -> None:
        if msg_type == "history":
            received.append((msg_type, payload))  # type: ignore[arg-type]

    replay = ReplayBleakClient(
        "AA:BB:CC:DD:EE:FF", notifications=[chunk]
    )
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_timeout = 0.1  # short timeout for test

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(on_data)

        # fetch_history sends 01 05 00, then waits for silence timeout
        await client.fetch_history()

    await replay.disconnect()

    # History data delivered via callback (complete reassembled buffer)
    assert len(received) >= 1
    # The immediate per-chunk callback + the fetch_history completion callback
    # both deliver the same chunk data
    assert any(p == chunk for _, p in received if isinstance(p, bytes))


@pytest.mark.asyncio
async def test_fetch_history_undersized_packet_delivered_not_dropped() -> None:
    """Sub-20-byte DATA packets are delivered raw, never silently dropped.

    Real captures show 14-byte DATA packets alongside ~415-byte history
    notifications; the size heuristic must not discard them.
    """
    received: list[tuple[str, bytes]] = []

    def on_data(msg_type: str, payload: object) -> None:
        if msg_type == "history":
            received.append((msg_type, payload))  # type: ignore[arg-type]

    short_packet = bytes(range(1, 15))  # 14-byte DATA packet
    replay = ReplayBleakClient(
        "AA:BB:CC:DD:EE:FF", notifications=[short_packet]
    )
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_timeout = 0.1

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(on_data)
        await asyncio.sleep(0.5)

    await client.stop_stream()
    await replay.disconnect()

    # Delivered raw via callback ...
    assert len(received) == 1
    assert received[0][1] == short_packet
    # ... but not folded into the chunk-reassembly buffer (>20-byte chunks only)
    assert len(client._history_buffer) == 0


@pytest.mark.asyncio
async def test_fetch_history_deadline_when_device_silent() -> None:
    """fetch_history must return on the hard deadline with a silent device."""
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF", notifications=[])
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_download_timeout = 0.2
    client._history_timeout = 60.0  # silence path must not fire first

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(lambda m, p: None)
        start = time.monotonic()
        result = await client.fetch_history()
        assert result.termination is HistoryTermination.DEADLINE
        assert result.data == b""
        elapsed = time.monotonic() - start

    await client.stop_stream()
    await replay.disconnect()
    assert 0.1 <= elapsed < 5.0, f"fetch_history took {elapsed:.2f}s"


@pytest.mark.asyncio
async def test_fetch_history_aborts_on_disconnect() -> None:
    """fetch_history must terminate when the device disconnects mid-download."""
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF", notifications=[])
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_download_timeout = 60.0
    client._history_timeout = 60.0

    async def disconnect_later() -> None:
        await asyncio.sleep(0.2)
        await replay.disconnect()

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        start = time.monotonic()
        result, _ = await asyncio.gather(client.fetch_history(), disconnect_later())
        assert result.termination is HistoryTermination.DISCONNECTED
        elapsed = time.monotonic() - start

    await client.stop_stream()
    await replay.disconnect()
    assert 0.1 <= elapsed < 5.0, f"fetch_history took {elapsed:.2f}s"


# ---------------------------------------------------------------------------
# 7-byte live packet integration tests (real hardware format)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_flow2client_live_stream_decodes_7byte_data_packet() -> None:
    """A 7-byte live DATA notification is decoded as a live PM2.5 reading.

    Real hardware sends 01 02 00 XX XX 00 00 on the DATA characteristic;
    previously these were misclassified as undersized history packets.
    """
    received: list[tuple[str, float]] = []

    def on_data(msg_type: str, payload: object) -> None:
        if msg_type == "live":
            received.append((msg_type, payload))  # type: ignore[arg-type]

    # 01 02 00 80 3a 00 00 -> 14.976 µg/m³
    pkt = bytes([0x01, 0x02, 0x00, 0x80, 0x3A, 0x00, 0x00])
    replay = await _run_client_with_replay([pkt], on_data)

    await asyncio.sleep(0.2)
    await replay.disconnect()

    assert received == [("live", 14.976)]


@pytest.mark.asyncio
async def test_flow2client_command_indication_decodes_7byte_live() -> None:
    """A 7-byte COMMAND indication matching the live pattern is decoded as live.

    The live-polish run showed 01 02 00 c0 84 00 00 arriving on the COMMAND
    indication channel.  Previously _command_handler dropped all COMMAND
    indications, so live readings on that channel were missed entirely.

    """
    received: list[tuple[str, float]] = []

    def on_data(msg_type: str, payload: object) -> None:
        if msg_type == "live":
            received.append((msg_type, payload))  # type: ignore[arg-type]

    pkt = bytes([0x01, 0x02, 0x00, 0xC0, 0x84, 0x00, 0x00])  # 33.984 µg/m³
    replay = ReplayBleakClient(
        "AA:BB:CC:DD:EE:FF", notifications=[(UUID_COMMAND, pkt)]
    )
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    with patch("flow_bt.client.BleakClient", return_value=replay), patch.object(
        client, "_notification_handler"
    ) as data_handler:
        await client.connect()
        await client.start_stream(on_data)
        await asyncio.sleep(0.2)
        await client.disconnect()
        data_handler.assert_not_called()

    assert received == [("live", 33.984)]


@pytest.mark.asyncio
async def test_flow2client_7byte_non_live_data_delivered_as_history() -> None:
    """A 7-byte DATA packet that does not match the live pattern is delivered
    raw as history, never silently dropped."""
    received: list[tuple[str, bytes]] = []

    def on_data(msg_type: str, payload: object) -> None:
        if msg_type == "history":
            received.append((msg_type, payload))  # type: ignore[arg-type]

    # 7 bytes but wrong header/footer -> not a live packet
    pkt = bytes(range(1, 8))  # 01 02 03 04 05 06 07 (no 00 00 footer)
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF", notifications=[pkt])

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(on_data)

    await asyncio.sleep(0.2)
    await replay.disconnect()

    assert len(received) >= 1
    assert received[0][0] == "history"
    assert received[0][1] == pkt
    assert len(client._history_buffer) == 0  # not folded into reassembly buffer



@pytest.mark.asyncio
async def test_history_preserves_short_and_live_shaped_data() -> None:
    """DATA during a history request must not be classified by packet length."""
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_timeout = 0.1
    chunks = [b"\x01", b"\x01\x02\x00\x01\x00\x00\x00", bytes(20), bytes(13)]
    received: list[tuple[str, object]] = []

    async def inject() -> None:
        while not any(w[1] == CMD_FETCH_HISTORY for w in replay.writes):
            await asyncio.sleep(0.005)
        for chunk in chunks:
            replay.inject_notification(chunk, UUID_DATA)

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(lambda m, p: received.append((m, p)))
        try:
            (result, _) = await asyncio.wait_for(
                asyncio.gather(client.fetch_history(), inject()), timeout=5
            )
        finally:
            await client.disconnect()

    assert result.data == b"".join(chunks)
    assert not client._history_buffer
    assert received == [("history", chunk) for chunk in chunks] + [
        ("history", b"".join(chunks))
    ]
    assert not client._history_active


@pytest.mark.asyncio
async def test_replay_routes_and_unsubscribes_individual_characteristics() -> None:
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    received: list[tuple[int | str, bytes]] = []

    def data_callback(sender: int | str, data: bytearray) -> None:
        assert sender == UUID_DATA
        received.append((UUID_DATA, bytes(data)))

    def command_callback(sender: int | str, data: bytearray) -> None:
        assert sender == UUID_COMMAND
        received.append((UUID_COMMAND, bytes(data)))

    await replay.connect()
    try:
        await replay.start_notify(UUID_DATA, data_callback)
        await replay.start_notify(UUID_COMMAND, command_callback)
        replay.inject_notification(b"data", UUID_DATA)
        replay.inject_notification(b"command", UUID_COMMAND)
        await asyncio.sleep(0.1)
        await replay.stop_notify(UUID_DATA)
        replay.inject_notification(b"ignored", UUID_DATA)
        replay.inject_notification(b"still subscribed", UUID_COMMAND)
        await asyncio.sleep(0.1)
    finally:
        await replay.disconnect()

    assert received == [
        (UUID_DATA, b"data"),
        (UUID_COMMAND, b"command"),
        (UUID_COMMAND, b"still subscribed"),
    ]


@pytest.mark.asyncio
async def test_replay_drops_stale_subscription_packets() -> None:
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    received: list[bytes] = []
    await replay.connect()
    await replay.start_notify(UUID_DATA, lambda s, d: None)
    await replay.start_notify(UUID_COMMAND, lambda s, d: None)
    replay.inject_notification(b"stale", UUID_DATA)
    await replay.stop_notify(UUID_DATA)
    await replay.start_notify(UUID_DATA, lambda s, d: received.append(bytes(d)))
    replay.inject_notification(b"fresh", UUID_DATA)
    await asyncio.sleep(0.1)
    await replay.stop_notify(UUID_DATA)
    await replay.stop_notify(UUID_COMMAND)
    assert replay._notify_task is None
    await replay.disconnect()
    assert received == [b"fresh"]


@pytest.mark.asyncio
async def test_replay_callback_failure_allows_reconnect() -> None:
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    received: list[bytes] = []

    def fail(sender: int | str, data: bytearray) -> None:
        raise RuntimeError("callback failure")

    await replay.connect()
    await replay.start_notify(UUID_DATA, fail)
    replay.inject_notification(b"fail", UUID_DATA)
    await asyncio.sleep(0.1)
    await replay.disconnect()
    assert replay._notify_task is None
    assert not replay.subscriptions
    await replay.connect()
    await replay.start_notify(UUID_DATA, lambda s, d: received.append(bytes(d)))
    replay.inject_notification(b"fresh", UUID_DATA)
    await asyncio.sleep(0.1)
    await replay.disconnect()
    assert received == [b"fresh"]


@pytest.mark.asyncio
async def test_history_retry_requires_fresh_connection() -> None:
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_timeout = 0.01
    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        try:
            await client.fetch_history()
            with pytest.raises(RuntimeError, match="Reconnect"):
                await client.fetch_history()
        finally:
            await client.disconnect()


@pytest.mark.asyncio
async def test_history_deadline_includes_command_write() -> None:
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_download_timeout = 0.05
    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        try:
            async def blocked_write(*args: object, **kwargs: object) -> None:
                await asyncio.Event().wait()

            with patch.object(replay, "write_gatt_char", blocked_write):
                result = await asyncio.wait_for(client.fetch_history(), timeout=1)
            assert result.termination is HistoryTermination.DEADLINE
            assert result.data == b""
            assert not client._history_active
        finally:
            await client.disconnect()


@pytest.mark.asyncio
async def test_history_retries_are_spaced() -> None:
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_page_stall = 0.75
    client._history_timeout = 1.6
    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        try:
            result = await client.fetch_history()
            assert result.termination is HistoryTermination.SILENCE
            requests = [w for w in replay.writes if w[1] == CMD_FETCH_HISTORY]
            assert len(requests) == 2
        finally:
            await client.disconnect()


@pytest.mark.asyncio
async def test_callback_error_does_not_break_history_delivery(
    caplog: pytest.LogCaptureFixture,
) -> None:
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_timeout = 0.05
    chunk = b"history fragment"
    delivered: list[object] = []

    def callback(msg_type: str, payload: object) -> None:
        delivered.append(payload)
        raise ValueError("application callback failed")

    async def inject() -> None:
        while not any(w[1] == CMD_FETCH_HISTORY for w in replay.writes):
            await asyncio.sleep(0.005)
        replay.inject_notification(chunk, UUID_DATA)

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(callback)
        try:
            result, _ = await asyncio.wait_for(
                asyncio.gather(client.fetch_history(), inject()), timeout=3
            )
            assert result.data == chunk
            assert delivered == [chunk, chunk]
            replay.inject_notification(bytes(32), UUID_DATA)
            await asyncio.sleep(0.1)
            assert delivered == [chunk, chunk, bytes(32)]
            assert caplog.text.count("Application data callback failed") == 3
            assert not client._history_buffer
        finally:
            await client.disconnect()


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel", [True, False])
async def test_history_buffer_released_on_failed_fetch(cancel: bool) -> None:
    replay = ReplayBleakClient("AA:BB:CC:DD:EE:FF")
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    received = asyncio.Event()
    release_write = asyncio.Event()
    chunk = b"partial history"

    def callback(msg_type: str, payload: object) -> None:
        if msg_type == "history" and payload == chunk:
            received.set()

    async def blocked_write(*args: object, **kwargs: object) -> None:
        replay.inject_notification(chunk, UUID_DATA)
        await release_write.wait()
        raise RuntimeError("write failed")

    with patch("flow_bt.client.BleakClient", return_value=replay):
        await client.connect()
        await client.start_stream(callback)
        # Let the keep-alive run before replacing the history command write.
        await asyncio.sleep(0)
        try:
            with patch.object(replay, "write_gatt_char", blocked_write):
                task = asyncio.create_task(client.fetch_history())
                try:
                    await asyncio.wait_for(received.wait(), timeout=2)
                    assert bytes(client._history_buffer) == chunk
                    if cancel:
                        task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await task
                    else:
                        release_write.set()
                        with pytest.raises(RuntimeError, match="write failed"):
                            await task
                    assert not client._history_active
                    assert not client._history_buffer
                finally:
                    if not task.done():
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
        finally:
            await client.disconnect()


@pytest.mark.asyncio
async def test_aborted_fetch_ignores_late_data() -> None:
    client = Flow2Client("AA:BB:CC:DD:EE:FF")
    client._history_active = True
    await client.stop_stream()
    assert client._history_aborted
    client._notification_handler(UUID_DATA, bytearray(b"late fragment"))
    assert not client._history_buffer
