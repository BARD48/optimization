"""A local snapshot that knows how old it can be at most.

Many services read a value on each request only to make sure that it has not changed. A pushed
notice of each change would save the reads, but silence proves nothing: the connection may be dead.
So a marker is sent through the same channel now and then. When it comes back, every change that
was published before it was sent has arrived too. If none did, the snapshot was still current at
that moment, and its age counts from there.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import time
from collections.abc import Awaitable, Callable
from typing import Generic, Protocol, Self, TypeVar

T = TypeVar("T")


class SendMarker(Protocol):
    """The sending side of a channel that delivers in order and also to its sender."""

    async def __call__(self, marker: int, /) -> None:
        """Send ``marker``; it comes back behind every change published before this call."""


class ProvenSnapshot(Generic[T]):
    """One value of a remote source, read again only when it may have changed.

    ``read()`` returns ``(version, value)``; versions are whole numbers that only grow. The code
    that listens to the channel reports what it hears, in order: :meth:`channel_up` once the
    subscription stands, :meth:`changed` for each pushed version, :meth:`marker_returned` for each
    marker, :meth:`channel_lost` when the connection breaks. ``max_age`` is the greatest age in
    seconds that a caller accepts; ``clock`` must be monotonic.

    A change must be published together with its commit. If it is published later, that delay adds
    to the age. For coroutines of one event loop; not thread-safe. Use it as ``async with`` or call
    :meth:`aclose`.
    """

    def __init__(
        self,
        read: Callable[[], Awaitable[tuple[int, T]]],
        send_marker: SendMarker,
        *,
        max_age: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not max_age > 0:
            raise ValueError("max_age must be above 0")
        self._read = read
        self._send_marker = send_marker
        self._max_age = max_age
        self._clock = clock
        self._held: tuple[int, T] | None = None
        # The latest moment at which the held version is known to have been the newest one.
        self._current_at: float | None = None
        self._heard: int | None = None  # the newest version that was announced or read
        self._connection = 0  # another number after each break and each start of the channel
        self._up = False
        self._covered = False  # the channel has been up since before the held value was read
        self._markers: dict[int, float] = {}
        self._numbers = itertools.count(1)
        self._reads = 0
        self._reading: asyncio.Task[tuple[int, int, float]] | None = None
        self._closed = False

    # What the channel says

    def channel_up(self) -> None:
        """The subscription stands: every change from now on will be reported."""
        self.channel_lost()
        self._up = True

    def channel_lost(self) -> None:
        """Changes may be missed from now on, so each request reads until the channel is back."""
        self._connection += 1
        self._up = self._covered = False
        self._current_at = None
        self._markers.clear()

    def changed(self, version: int) -> None:
        """A change was published. Late and repeated notices do no harm."""
        self._heard = version if self._heard is None else max(self._heard, version)

    def marker_returned(self, marker: int) -> None:
        """A marker came back. Unknown ones, from before a break or from others, are ignored."""
        sent_at = self._markers.pop(marker, None)
        if sent_at is None or not self._covered or self._current_at is None:
            return
        if self._is_newest():
            self._current_at = max(self._current_at, sent_at)

    # What keeps the proof young

    async def beat(self) -> None:
        """Send one marker, if the channel is up. A failure counts as a lost channel, and raises."""
        if not self._up:
            return
        now = self._clock()
        # Markers that would prove too little by now are given up, so they cannot pile up.
        self._markers = {m: at for m, at in self._markers.items() if now - at <= self._max_age}
        marker = next(self._numbers)
        self._markers[marker] = now
        connection = self._connection
        try:
            await self._send_marker(marker)
        except Exception:
            if connection == self._connection:
                self.channel_lost()
            raise

    async def run(
        self, every: float, *, sleep: Callable[[float], Awaitable[object]] = asyncio.sleep
    ) -> None:
        """:meth:`beat` every ``every`` seconds, until cancelled. A failed beat is not raised."""
        if not 0 < every < self._max_age:
            raise ValueError("every must be above 0 and below max_age")
        while True:
            with contextlib.suppress(Exception):
                await self.beat()
            await sleep(every)

    # What requests use

    def greatest_age(self) -> float | None:
        """How old the snapshot can be at most, in seconds; ``None`` if that is not known."""
        if self._up and self._current_at is not None and self._is_newest():
            return self._clock() - self._current_at
        return None

    async def get(self) -> T:
        """The value, never older than ``max_age``; read from the source if that is not proven.

        Callers share a read that is running, unless it may have missed a change they could know
        about. Raises what ``read`` raised, and :class:`RuntimeError` after :meth:`aclose`.
        """
        earlier = self._reads
        if self._closed:
            raise RuntimeError("this snapshot was closed")
        while True:
            age = self.greatest_age()
            if self._held is not None and age is not None and age <= self._max_age:
                return self._held[1]
            if self._reading is None or self._reading.done():
                self._reads += 1
                self._reading = asyncio.create_task(self._refresh(self._reads))
                self._reading.add_done_callback(lambda task: task.cancelled() or task.exception())
            reading = self._reading
            await asyncio.wait({reading})  # a cancelled caller does not stop it
            if self._closed:
                raise RuntimeError("this snapshot was closed")
            if reading.cancelled():
                raise RuntimeError("the read was cancelled")
            number, version, began = reading.result()
            young = self._clock() - began <= self._max_age and version == self._heard
            # A read that began after this call is as good as a read of one's own.
            if self._held is not None and (number > earlier or young):
                return self._held[1]

    async def aclose(self) -> None:
        """Stop a running read. The task of :meth:`run` belongs to whoever started it."""
        self._closed = True
        self.channel_lost()
        if self._reading is not None and not self._reading.done():
            self._reading.cancel()
            await asyncio.wait({self._reading})
        self._held = None

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    def _is_newest(self) -> bool:
        return self._held is not None and self._held[0] == self._heard

    async def _refresh(self, number: int) -> tuple[int, int, float]:
        began, connection, up = self._clock(), self._connection, self._up
        version, value = await self._read()
        self.changed(version)
        if self._held is None or version >= self._held[0]:  # an older one never replaces a newer
            self._held = (version, value)
            self._current_at = began
            self._covered = up and connection == self._connection
        return number, version, began
