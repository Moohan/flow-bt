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
from collections.abc import Callable, Sequence

logger = logging.getLogger(__name__)

# bleak-style notification callback: (characteristic_handle, data)
Characteristic = int | str
NotifyCallback = Callable[[Characteristic, bytearray], None]


class ReplayBleakClient:
    """A test double for :class:`bleak.BleakClient` that replays notifications."""

    def __init__(
        self,
        address: str,
        notifications: Sequence[bytes | tuple[Characteristic, bytes]] | None = None,
        *,
        connect_delay: float = 0.0,
    ) -> None:
        """Initialize the replay client.

        Args:
            address: Bluetooth MAC address (stored, never used for real I/O).
            notifications: Byte payloads (first subscription) or tagged
                (characteristic, payload) pairs in capture order.
            connect_delay: Artificial delay (seconds) before connect completes,
                useful for testing connection timeouts.
        """
        self.address = address
        self._notifications = list(notifications or [])
        self._connect_delay = connect_delay
        self._connected = False
        self._queue: asyncio.Queue[tuple[Characteristic, int, bytes]] = (
            asyncio.Queue()
        )
        self._notify_task: asyncio.Task[None] | None = None
        self._callbacks: dict[Characteristic, tuple[int, NotifyCallback]] = {}
        self._generation = 0
        self._next_preloaded = 0
        self._first_subscription: Characteristic | None = None
        self._lifecycle_lock = asyncio.Lock()
        self._writes: list[tuple[Characteristic, bytes, bool]] = []
        self._subscriptions: list[Characteristic] = []
        self._lock = asyncio.Lock()

    @property
    def is_connected(self) -> bool:
        """Return True if the replay client is connected."""
        return self._connected

    @property
    def writes(self) -> list[tuple[Characteristic, bytes, bool]]:
        """Return all recorded characteristic writes (handle, data, response)."""
        return list(self._writes)

    @property
    def subscriptions(self) -> list[Characteristic]:
        """Return all subscribed characteristic handles (in order)."""
        return list(self._subscriptions)

    async def connect(self) -> None:
        """Simulate connecting to the device."""
        async with self._lifecycle_lock:
            if self._connect_delay > 0:
                await asyncio.sleep(self._connect_delay)
            self._connected = True
            logger.info("[replay] Connected to %s", self.address)

    async def disconnect(self) -> None:
        """Simulate disconnecting from the device."""
        async with self._lifecycle_lock:
            self._connected = False
            try:
                await self._stop_notify_task()
            finally:
                self._callbacks.clear()
                self._subscriptions.clear()
                self._queue = asyncio.Queue()
                self._next_preloaded = 0
                self._first_subscription = None
            logger.info("[replay] Disconnected from %s", self.address)

    async def start_notify(
        self, characteristic: Characteristic, callback: NotifyCallback
    ) -> None:
        """Register an independent characteristic subscription."""
        async with self._lifecycle_lock:
            if not self._connected:
                raise RuntimeError("Client not connected")
            self._generation += 1
            self._callbacks[characteristic] = (self._generation, callback)
            if characteristic not in self._subscriptions:
                self._subscriptions.append(characteristic)
            if self._first_subscription is None:
                self._first_subscription = characteristic
            if self._notify_task is None or self._notify_task.done():
                await self._stop_notify_task()
                self._notify_task = asyncio.create_task(self._notify_loop())
            self._prime_notifications()

    def _prime_notifications(self) -> None:
        """Queue the next captured packet only once its channel is subscribed."""
        while self._next_preloaded < len(self._notifications):
            item = self._notifications[self._next_preloaded]
            if isinstance(item, bytes):
                characteristic, payload = self._first_subscription, item
            else:
                characteristic, payload = item
            if characteristic is None or characteristic not in self._callbacks:
                break
            self.inject_notification(payload, characteristic)
            self._next_preloaded += 1

    async def stop_notify(self, characteristic: Characteristic) -> None:
        """Unsubscribe only the specified characteristic."""
        async with self._lifecycle_lock:
            self._callbacks.pop(characteristic, None)
            if characteristic in self._subscriptions:
                self._subscriptions.remove(characteristic)
            if not self._callbacks:
                await self._stop_notify_task()

    async def write_gatt_char(
        self, characteristic: Characteristic, data: bytes, response: bool = True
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

    async def read_gatt_char(self, characteristic: Characteristic) -> bytes:
        """Return an empty byte string for any read (no real device state)."""
        return b""

    def inject_notification(
        self, data: bytes, characteristic: Characteristic | None = None
    ) -> None:
        """Queue a payload for one characteristic, defaulting to the first."""
        if characteristic is None:
            if not self._subscriptions:
                return
            characteristic = self._subscriptions[0]
        subscription = self._callbacks.get(characteristic)
        if subscription is not None:
            generation, _ = subscription
            self._queue.put_nowait((characteristic, generation, bytes(data)))

    async def _notify_loop(self) -> None:
        """Deliver only to the subscription active when a packet was queued."""
        while self._connected:
            characteristic, generation, payload = await self._queue.get()
            subscription = self._callbacks.get(characteristic)
            if subscription is not None and subscription[0] == generation:
                subscription[1](characteristic, bytearray(payload))

    async def _stop_notify_task(self) -> None:
        task, self._notify_task = self._notify_task, None
        if task is not None:
            task.cancel()
            result = (await asyncio.gather(task, return_exceptions=True))[0]
            if isinstance(result, Exception):
                logger.warning("[replay] Notification callback failed: %s", result)
