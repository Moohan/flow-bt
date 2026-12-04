"""Replay backend that feeds recorded notifications into a :class:`Flow2Client`.

``ReplayBleakClient`` mimics the subset of the :class:`bleak.BleakClient` API
used by :class:`flow_bt.client.Flow2Client`` (``connect``, ``disconnect``,
``start_notify``, ``stop_notify``, ``write_gatt_char``, ``is_connected``) but
instead of talking to a real BLE device it pushes notification bytes through
an :class:`asyncio.Queue`, exactly as bleak would deliver them to a
notification callback.

This lets every parser and lifecycle test run without Bluetooth hardware.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

logger = logging.getLogger(__name__)

# bleak-style notification callback: (characteristic_handle, data)
NotifyCallback = Callable[[int, bytearray], None]


class ReplayBleakClient:
    """A test double for :class:`bleak.BleakClient` that replays notifications."""

    def __init__(
        self,
        address: str,
        notifications: list[bytes] | None = None,
        *,
        connect_delay: float = 0.0,
    ) -> None:
        """Initialize the replay client.

        Args:
            address: Bluetooth MAC address (stored, never used for real I/O).
            notifications: Optional list of byte payloads to deliver as
                notifications after connect.  If None, no notifications are
                delivered — matching the empty research fixtures.
            connect_delay: Artificial delay (seconds) before connect completes,
                useful for testing connection timeouts.
        """
        self.address = address
        self._notifications = list(notifications or [])
        self._connect_delay = connect_delay
        self._connected = False
        self._queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._notify_task: asyncio.Task[None] | None = None
        self._callbacks: list[NotifyCallback] = []
        self._queue_primed = False
        self._writes: list[tuple[int, bytes, bool]] = []
        self._subscriptions: list[int] = []
        self._lock = asyncio.Lock()

    @property
    def is_connected(self) -> bool:
        """Return True if the replay client is connected."""
        return self._connected

    @property
    def writes(self) -> list[tuple[int, bytes, bool]]:
        """Return all recorded characteristic writes (handle, data, response)."""
        return list(self._writes)

    @property
    def subscriptions(self) -> list[int]:
        """Return all subscribed characteristic handles (in order)."""
        return list(self._subscriptions)

    async def connect(self) -> None:
        """Simulate connecting to the device."""
        if self._connect_delay > 0:
            await asyncio.sleep(self._connect_delay)
        self._connected = True
        logger.info("[replay] Connected to %s", self.address)

    async def disconnect(self) -> None:
        """Simulate disconnecting from the device."""
        self._stop_notify_task()
        self._connected = False
        logger.info("[replay] Disconnected from %s", self.address)

    async def start_notify(
        self, characteristic: int, callback: NotifyCallback
    ) -> None:
        """Begin delivering queued notifications to *callback*.

        Multiple characteristics may be subscribed; each callback is
        registered and all pre-loaded notifications are delivered to all
        callbacks (queued only once).

        Args:
            characteristic: Characteristic handle (ignored, recorded only).
            callback: Function called with ``(handle, data)`` for each
                notification.
        """
        if not self._connected:
            raise RuntimeError("Client not connected")
        self._callbacks.append(callback)
        self._subscriptions.append(characteristic)
        if self._notify_task is None:
            self._notify_task = asyncio.create_task(self._notify_loop(characteristic))
            # Prime the queue with any pre-loaded notifications (once only)
            for payload in self._notifications:
                self._queue.put_nowait(payload)

    async def stop_notify(self, characteristic: int) -> None:
        """Stop delivering notifications."""
        self._stop_notify_task()

    async def write_gatt_char(
        self, characteristic: int, data: bytes, response: bool = True
    ) -> None:
        """Record a characteristic write (no real I/O)."""
        async with self._lock:
            self._writes.append((characteristic, bytes(data), response))
        logger.debug(
            "[replay] Write handle=%s data=%s response=%s",
            characteristic,
            data.hex(),
            response,
        )

    async def read_gatt_char(self, characteristic: int) -> bytes:
        """Return an empty byte string for any read (no real device state)."""
        return b""

    def inject_notification(self, data: bytes) -> None:
        """Push a notification payload into the delivery queue (test helper)."""
        self._queue.put_nowait(bytes(data))

    async def _notify_loop(self, characteristic: int) -> None:
        """Internal task: pull from the queue and invoke the callback."""
        try:
            while self._connected:
                try:
                    payload = await asyncio.wait_for(self._queue.get(), timeout=0.5)
                except TimeoutError:
                    continue
                for callback in self._callbacks:
                    callback(characteristic, bytearray(payload))
        except asyncio.CancelledError:
            logger.debug("[replay] Notify loop cancelled")
            raise

    def _stop_notify_task(self) -> None:
        if self._notify_task is not None:
            self._notify_task.cancel()
            self._notify_task = None
        self._callbacks.clear()
        self._subscriptions.clear()
        self._queue_primed = False
