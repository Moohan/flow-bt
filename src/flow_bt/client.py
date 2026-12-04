"""Flow 2 BLE client implementation."""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable

from bleak import BleakClient

from .constants import (
    CMD_ACTIVATE,
    CMD_FETCH_HISTORY,
    CMD_STATUS_PREAMBLE,
    LIVE_DATA_PACKET_SIZE,
    UUID_AUTH,
    UUID_BATTERY,
    UUID_COMMAND,
    UUID_DATA,
    build_auth_payload,
)
from .exceptions import (
    AuthWriteError,
    Flow2ConnectionError,
    NotConnectedError,
)
from .protocol import decode_live_pm_value

logger = logging.getLogger(__name__)

# Type aliases for data callback
DataCallback = Callable[[str, float | bytes | None], None]


class Flow2Client:
    """Client for interacting with Flow 2 air quality monitors via BLE.

    This client handles connection, authentication, live data streaming,
    and historical data retrieval from Flow 2 devices.

    Example:
        >>> async def on_data(msg_type: str, payload: float | bytes | None) -> None:
        ...     if msg_type == "live":
        ...         print(f"PM2.5: {payload:.2f}")
        ...
        >>> client = Flow2Client("<device_address>")
        >>> await client.connect()
        >>> await client.start_stream(on_data)
        >>> await asyncio.sleep(10)
        >>> await client.disconnect()
    """

    def __init__(self, address: str) -> None:
        """Initialize the Flow2 client.

        Args:
            address: Bluetooth MAC address of the Flow 2 device
        """
        self.address = address
        self.client: BleakClient | None = None
        self.is_streaming = False
        self._keep_alive_task: asyncio.Task[None] | None = None
        self._data_callback: DataCallback | None = None
        # DATA notify + COMMAND indicate are subscribed (CCCD configured) so
        # that Write-With-Response to the COMMAND characteristic is accepted.
        # Renewed on every connect; reset on disconnect.
        self._subscriptions: set[str] = set()
        self._lifecycle_lock = asyncio.Lock()
        self._authenticated = False
        self._cleanup_timeout = 10.0

        # History download state
        self._history_active = False
        self._history_attempted = False
        self._history_aborted = False
        self._history_buffer = bytearray()
        self._history_complete = asyncio.Event()
        self._last_history_time: float | None = None
        self._history_timeout = 10.0  # seconds of silence before download complete
        self._history_download_timeout = 120.0  # hard overall deadline (~68 s captured)
        self._history_page_stall = 5.0  # silence before re-requesting the next page
        self._history_page_reattempts = 3  # max CMD_FETCH_HISTORY re-requests
        # Last COMMAND ``05 <LE-uint32>`` status indication value, if any.
        # Observed in the R10 capture (min 13, max 717; final value equals the
        # final chunk's byte count), but its exact semantics are undetermined,
        # so it is logged only -- never used as a hard end signal.
        self._last_status_indication: int | None = None

    @property
    def _subscribed(self) -> bool:
        return {UUID_DATA, UUID_COMMAND} <= self._subscriptions

    async def _subscribe(self) -> None:
        assert self.client is not None
        if UUID_DATA not in self._subscriptions:
            await self.client.start_notify(
                UUID_DATA, self._notification_handler  # type: ignore[arg-type]
            )
            self._subscriptions.add(UUID_DATA)
        if UUID_COMMAND not in self._subscriptions:
            await self.client.start_notify(
                UUID_COMMAND, self._command_handler  # type: ignore[arg-type]
            )
            self._subscriptions.add(UUID_COMMAND)

    async def connect(self) -> None:
        """Connect and authenticate, restoring missing subscriptions if needed."""
        async with self._lifecycle_lock:
            await self._connect()

    async def _connect(self) -> None:
        """Connect to the device and perform authentication.

        Raises:
            Flow2ConnectionError: If connection fails
            AuthWriteError: If the time-payload AUTH write fails
        """
        if self.client and self.client.is_connected:
            if self._authenticated:
                await self._subscribe()
                return
            await self._disconnect()

        self._subscriptions.clear()
        self._authenticated = False
        logger.info("Connecting to Flow device...")
        try:
            self.client = BleakClient(self.address, timeout=20.0)
            await self.client.connect()
            self._history_attempted = False
            logger.info("Connected.")

            # Subscribe before writing: the COMMAND characteristic (indicate)
            # rejects Write-With-Response with ATT 0xFD
            # ("CCCD Improperly Configured") until notifications are enabled --
            # the proven R13 sequence subscribes first, then writes AUTH/02/03.
            await self._subscribe()

            # Authenticate with a fresh time-payload AUTH value (R13 model).
            # Sample the clock once so both AUTH fields refer to the same
            # instant; the ms field is derived from that same sample, so the
            # device-side invariant ms_today // 1000 == unix % 86400 holds.
            # A failure here is an AuthWriteError -- it propagates directly
            # (see the outer handler below) and is never confused with a
            # transport/connect failure.
            logger.info("Writing time-payload AUTH...")
            try:
                auth_payload = build_auth_payload(int(time.time()))
                await self.client.write_gatt_char(
                    UUID_AUTH, auth_payload, response=True
                )
            except AuthWriteError:
                raise
            except Exception as e:
                raise AuthWriteError(
                    f"Failed to write AUTH payload to {self.address}: {e}"
                ) from e
            logger.info("AUTH written (%d bytes).", len(auth_payload))

            # Preamble: 0x02 then 0x03 on COMMAND, per the proven R13 sequence
            # (AUTH -> 02 -> 03 -> 01 05 00). Nothing blocks waiting for the
            # 0x05 indication -- it is logged only if seen (see fetch_history).
            await self.client.write_gatt_char(
                UUID_COMMAND, CMD_ACTIVATE, response=True
            )
            await self.client.write_gatt_char(
                UUID_COMMAND, CMD_STATUS_PREAMBLE, response=True
            )
            self._authenticated = True

        except (AuthWriteError, asyncio.CancelledError):
            await self._cleanup_failed_connection()
            raise
        except Exception as e:
            await self._cleanup_failed_connection()
            raise Flow2ConnectionError(
                f"Could not connect to {self.address}: {e}"
            ) from e

    async def _cleanup_failed_connection(self) -> None:
        """Release a partially opened connection without masking its error."""
        try:
            await self._disconnect()
        except Exception:
            logger.warning("Cleanup after connection failure failed", exc_info=True)

    async def disconnect(self) -> None:
        """Stop streaming and disconnect from the device."""
        async with self._lifecycle_lock:
            await self._disconnect()

    async def _disconnect(self) -> None:
        try:
            await self._stop_stream()
        finally:
            self._authenticated = False
            try:
                if self.client and self.client.is_connected:
                    async with asyncio.timeout(self._cleanup_timeout):
                        await self.client.disconnect()
            finally:
                if self.client and not self.client.is_connected:
                    self.client = None
                    self._subscriptions.clear()
                self._data_callback = None

    async def read_battery(self) -> int | None:
        """Read the battery level from the device.

        Returns:
            Battery level as percentage (0-100), or None if read fails

        Raises:
            NotConnectedError: If client is not connected
        """
        if not self.client or not self.client.is_connected:
            raise NotConnectedError("Client not connected.")

        try:
            data = await self.client.read_gatt_char(UUID_BATTERY)
            level = int(data[0])
            logger.info(f"Battery Level: {level}%")
            return level
        except Exception as e:
            logger.error(f"Could not read battery: {e}")
            return None

    async def start_stream(self, callback: DataCallback) -> None:
        """Start streaming, serialised with connection and shutdown operations."""
        async with self._lifecycle_lock:
            await self._start_stream(callback)

    async def _start_stream(self, callback: DataCallback) -> None:
        """Start data streaming and keep-alive loop.

        Args:
            callback: Function called with (msg_type, payload) for each data packet.
                     msg_type is either "live" or "history".
                     For live data, payload is a float (PM2.5 value).
                     For history data, payload is bytes (raw packet).

        Raises:
            NotConnectedError: If client is not connected
        """
        if not self.client or not self.client.is_connected:
            raise NotConnectedError("Client not connected.")

        if self.is_streaming:
            self._data_callback = callback
            return

        self._data_callback = callback
        try:
            await self._subscribe()
            await self.client.write_gatt_char(UUID_COMMAND, CMD_ACTIVATE, response=True)
        except (Exception, asyncio.CancelledError):
            self._data_callback = None
            await self._unsubscribe()
            raise

        # Start keep-alive loop only after activation succeeds.
        self.is_streaming = True
        self._keep_alive_task = asyncio.create_task(self._keep_alive_loop())
        logger.info("Streaming started.")

    async def stop_stream(self) -> None:
        """Stop streaming and release subscriptions."""
        async with self._lifecycle_lock:
            await self._stop_stream()

    async def _unsubscribe(self) -> None:
        if not self.client or not self.client.is_connected:
            self._subscriptions.clear()
            return
        for characteristic in tuple(self._subscriptions):
            try:
                async with asyncio.timeout(self._cleanup_timeout):
                    await self.client.stop_notify(characteristic)
            except Exception:
                logger.warning("Error stopping %s notifications", characteristic,
                               exc_info=True)
            else:
                self._subscriptions.discard(characteristic)

    async def _stop_stream(self) -> None:
        self.is_streaming = False
        if self._history_active:
            self._history_aborted = True
            self._history_complete.set()
        self._data_callback = None
        task, self._keep_alive_task = self._keep_alive_task, None
        try:
            if task is not None:
                task.cancel()
                async with asyncio.timeout(self._cleanup_timeout):
                    await asyncio.gather(task, return_exceptions=True)
        finally:
            await self._unsubscribe()

    # History download state machine (see docs/research/command-write-inventory.md
    # section 9 and docs/handoffs/C6.md):
    #
    #   1. Send CMD_FETCH_HISTORY ("01 05 00") to start the DATA stream.
    #   2. Wait for silence: if no DATA notification arrives within
    #      _history_page_stall seconds and we still have page re-attempts left,
    #      re-send CMD_FETCH_HISTORY to request the next page (pagination cursors
    #      are opaque device-issued tokens the client cannot synthesise).
    #   3. If silence persists past _history_page_reattempts re-requests, or the
    #      hard overall download deadline is reached, treat the download as
    #      ended (deadline path).
    #   4. Otherwise, once silence exceeds _history_timeout after the last DATA
    #      chunk, the download is complete (silence-end path).
    #
    # The "05 <LE-uint32>" COMMAND indications are progress hints only (their
    # semantics are undetermined) and are never used as a hard end signal.

    async def fetch_history(self) -> None:
        """Trigger the device to dump its history data.

        Uses the real command grammar recovered from the R10 bugreport capture
        (docs/research/command-write-inventory.md section 9):

        * ``CMD_FETCH_HISTORY`` (``01 05 00``) on the COMMAND characteristic
          starts the history DATA stream; the device then pushes DATA
          notifications in MTU-limited chunks (~240 bytes each).
        * Pagination uses ``CMD_HISTORY_PAGE`` (``06 <4-byte cursor>``), but
          the cursor is an opaque device-issued token that the PC cannot
          synthesise (all 91 observed cursors are distinct and non-monotonic).
          When the data flow stalls past :attr:`_history_page_stall`, the
          client re-sends ``CMD_FETCH_HISTORY`` to request the next page --
          mirroring the capture, where the app re-sends ``01 05 00`` every
          cycle -- up to :attr:`_history_page_reattempts` times.
        * ``05 <LE-uint32>`` COMMAND indications are progress/status hints
          (captured values 13..717; the final value equals the final chunk's
          byte count). Their exact semantics are undetermined, so they are
          tracked and logged only -- the download end signal remains the
          silence timeout after the last DATA chunk, bounded by the hard
          overall deadline.

        Reassembled history data is delivered via the data callback
        registered with :meth:`start_stream`. DATA has no proven live/history
        discriminator or end marker. Use one fetch per fresh BLE connection.

        Raises:
            NotConnectedError: If client is not connected or subscribed
            RuntimeError: If a fetch is active or already attempted this session
            Flow2ConnectionError: If streaming stops during a fetch
        """
        if not self.client or not self.client.is_connected:
            raise NotConnectedError("Client not connected.")

        if self._history_active:
            raise RuntimeError("History download already in progress")

        if not self._subscribed:
            raise NotConnectedError("History notifications are not subscribed.")

        if self._history_attempted:
            raise RuntimeError("Reconnect before another history download")
        self._history_attempted = True
        self._history_aborted = False
        self._history_active = True
        try:
            await self._fetch_history()
        finally:
            self._history_active = False

    async def _fetch_history(self) -> None:
        """Run a single history download with exclusive reassembly state."""
        assert self.client is not None
        # Reset history download state
        self._history_buffer.clear()
        self._history_complete.clear()
        self._last_status_indication = None
        self._last_history_time = time.monotonic()
        download_deadline = time.monotonic() + self._history_download_timeout
        page_requests = 1

        logger.info("Sending FETCH HISTORY command (01 05 00)...")
        await self.client.write_gatt_char(
            UUID_COMMAND, CMD_FETCH_HISTORY, response=True
        )

        # Wait for download to complete (silence-based termination), bounded
        # by a hard overall deadline so a silent device cannot block forever.
        # On a data-flow stall, re-request the next page with CMD_FETCH_HISTORY
        # (pagination cursors cannot be synthesised by the client).
        while not self._history_complete.is_set():
            if not self.client or not self.client.is_connected:
                logger.info("History download aborted: device disconnected")
                self._history_complete.set()
                break
            if time.monotonic() > download_deadline:
                logger.info(
                    "History download deadline reached: "
                    f"{len(self._history_buffer)} bytes buffered, "
                    f"no end-of-download marker seen"
                )
                self._history_complete.set()
                break
            now = time.monotonic()
            if self._last_history_time is not None:
                silence = now - self._last_history_time
                if silence > self._history_timeout:
                    logger.info(
                        f"History download complete: "
                        f"{len(self._history_buffer)} bytes "
                        f"after {silence:.1f}s silence"
                    )
                    self._history_complete.set()
                    break
                if (
                    silence > self._history_page_stall
                    and page_requests < self._history_page_reattempts
                ):
                    logger.info(
                        f"History data stalled for {silence:.1f}s: "
                        f"re-requesting next page (attempt {page_requests + 1})"
                    )
                    await self.client.write_gatt_char(
                        UUID_COMMAND, CMD_FETCH_HISTORY, response=True
                    )
                    page_requests += 1
                    # Do not reset _last_history_time here: genuine data flow
                    # updates it via the notification handler, so the silence
                    # end signal still fires on a real stall.
            await asyncio.sleep(0.5)

        if self._last_status_indication is not None:
            logger.info(
                "History download finished; last COMMAND status indication: %d",
                self._last_status_indication,
            )

        if self._history_aborted:
            raise Flow2ConnectionError("History download aborted by stream shutdown")

        # Deliver reassembled history data via callback
        history_data = bytes(self._history_buffer)
        if self._data_callback and history_data:
            self._data_callback("history", history_data)

    def _notification_handler(self, sender: int, data: bytearray) -> None:
        """Handle incoming data packets from the DATA characteristic.

        Live packets (20-byte float32 or 7-byte uint16 format observed on
        real hardware) are decoded for PM2.5 and delivered immediately.
        During an active history request every non-empty DATA notification
        is buffered in delivery order, irrespective of size or content.
        Outside a request, legacy live decoding and raw callbacks are retained.

        Args:
            sender: Characteristic handle
            data: Received data bytes
        """
        data_bytes = bytes(data)

        # During a history request DATA is an opaque byte stream. Packet
        # boundaries and lengths are transport details, not record framing.
        # In particular, a 20-byte chunk must not be decoded as legacy live PM.
        if self._history_active:
            if data_bytes:
                self._history_buffer.extend(data_bytes)
                self._last_history_time = time.monotonic()
                if self._data_callback:
                    self._data_callback("history", data_bytes)
            return

        # Outside a history request, retain the legacy live-packet behaviour.
        pm_value = decode_live_pm_value(data_bytes)
        if pm_value is not None:
            if self._data_callback:
                self._data_callback("live", pm_value)
            return

        if len(data) > LIVE_DATA_PACKET_SIZE:
            # History Data — buffer for chunk reassembly across notifications
            self._history_buffer.extend(data)
            self._last_history_time = time.monotonic()
            # Also deliver immediately for real-time processing
            if self._data_callback:
                self._data_callback("history", data_bytes)
        elif len(data) > 0:
            # Undersized DATA packet (non-live short frames, history
            # framing bytes seen on real captures).  Never silently drop
            # non-empty DATA: deliver raw bytes so the caller can inspect them.
            logger.info(
                "Undersized DATA packet (%d bytes): %s",
                len(data),
                data_bytes.hex(),
            )
            if self._data_callback:
                self._data_callback("history", data_bytes)
        else:
            logger.debug("Empty DATA packet received")

    def _command_handler(self, sender: int, data: bytearray) -> None:
        """Handle COMMAND characteristic indications.

        COMMAND indications may carry live readings (7-byte
        ``01 02 00 XX XX 00 00`` pattern observed on real hardware) in
        addition to status updates.  Matching indications are decoded as
        live PM2.5 readings and delivered via the data callback.  Other
        indications are logged at debug level.

        bleak automatically sends the ATT Confirmation for indications,
        so no manual confirmation is needed.

        Args:
            sender: Characteristic handle
            data: Received indication bytes
        """
        data_bytes = bytes(data)
        pm_value = decode_live_pm_value(data_bytes)
        if pm_value is not None:
            if self._data_callback:
                self._data_callback("live", pm_value)
            return
        # Track ``05 <LE-uint32>`` status indications (progress hint; see
        # fetch_history docstring -- semantics undetermined, logged only).
        if len(data_bytes) >= 5 and data_bytes[0] == 0x05:
            self._last_status_indication = int.from_bytes(
                data_bytes[1:5], "little"
            )
            logger.debug(
                f"COMMAND status indication: {data_bytes.hex()} "
                f"(LE-uint32={self._last_status_indication})"
            )
        else:
            logger.debug(f"COMMAND indication: {data_bytes.hex()}")

    async def _keep_alive_loop(self) -> None:
        """Send activation command periodically to keep stream alive."""
        try:
            while self.is_streaming:
                if self.client and self.client.is_connected:
                    await self.client.write_gatt_char(
                        UUID_COMMAND, CMD_ACTIVATE, response=False
                    )
                await asyncio.sleep(5)
        except asyncio.CancelledError:
            # Loop is cancelled when streaming stops; this exception is expected
            logger.debug("Keep-alive loop was cancelled as expected")
        except Exception as e:
            logger.error(f"Keep-alive error: {e}")
            self.is_streaming = False