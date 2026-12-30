"""Deliver the latest state now and then instead of every state at once."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Generic, Self, TypeVar

T = TypeVar("T")


def _log(error: Exception) -> None:
    logging.getLogger(__name__).error("an update could not be delivered", exc_info=error)


class Coalescer(Generic[T]):
    """Calls ``deliver(state)`` with the latest state, at most once in ``interval`` seconds.

    The first update after a quiet time is delivered at once. Later ones replace each other until
    the interval is over. Deliveries never overlap, and the last state is always delivered. An
    error goes to ``on_error`` (default: the log) and does not stop later deliveries.

    There is a task only while something is pending. For one event loop; it is not thread-safe.
    """

    def __init__(
        self,
        deliver: Callable[[T], Awaitable[object]],
        *,
        interval: float,
        on_error: Callable[[Exception], object] | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        if interval < 0:
            raise ValueError("interval must not be negative")
        self._deliver, self._interval = deliver, interval
        self._on_error = on_error or _log
        self._clock, self._sleep = clock, sleep
        self._pending: list[T] = []  # empty, or the latest state alone
        self._next_at = float("-inf")
        self._worker: asyncio.Task[None] | None = None
        self._closed = False

    def update(self, state: T) -> None:
        """Note the latest state and return at once. ``RuntimeError`` once closed."""
        if self._closed:
            raise RuntimeError("closed")
        self._pending[:] = [state]
        if self._worker is None or self._worker.done():
            self._worker = asyncio.get_running_loop().create_task(self._work())

    async def _work(self) -> None:
        while self._pending:
            left = self._next_at - self._clock()
            if left > 0:
                await self._sleep(left)
                continue
            state = self._pending.pop()
            self._next_at = self._clock() + self._interval
            try:
                await self._deliver(state)
            except Exception as error:
                self._on_error(error)

    async def aclose(self) -> None:
        """Take no more updates and wait until the last state has been delivered.

        The interval holds for the last delivery too, so this can take that long. If the caller is
        cancelled, the pending delivery is given up.
        """
        self._closed = True
        held_back = None
        while self._worker is not None and not self._worker.done():
            try:
                await asyncio.wait({self._worker})
            except asyncio.CancelledError as error:
                if held_back is None:
                    self._worker.cancel()
                held_back = error
        if held_back is not None:
            raise held_back

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()
