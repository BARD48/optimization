"""Let only as many tasks reach a bounded pool as it has places; the others wait at a gate."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Generic, TypeVar

R = TypeVar("R")


@dataclass
class Waits:
    """Seconds that all tasks together have waited, and where."""

    gate: float = 0.0
    pool: float = 0.0

    @property
    def total(self) -> float:
        return self.gate + self.pool


class GatedPool(Generic[R]):
    """``async with pool.lease() as resource:`` waits at the gate first, then in the pool.

    ``acquire()`` and ``release(resource)`` are those of the pool, and ``places`` is the size of
    the gate, normally that of the pool. A cancelled wait gives its place at the gate back. For one
    event loop; it is not thread-safe.
    """

    def __init__(
        self,
        acquire: Callable[[], Awaitable[R]],
        release: Callable[[R], object],
        *,
        places: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if places < 1:
            raise ValueError("places must be at least 1")
        self._acquire, self._release, self._clock = acquire, release, clock
        self._gate = asyncio.Semaphore(places)
        self.waits = Waits()

    @asynccontextmanager
    async def lease(self) -> AsyncIterator[R]:
        arrived = self._clock()
        async with self._gate:
            entered = self._clock()
            self.waits.gate += entered - arrived
            resource = await self._acquire()
            self.waits.pool += self._clock() - entered
            try:
                yield resource
            finally:
                self._release(resource)
