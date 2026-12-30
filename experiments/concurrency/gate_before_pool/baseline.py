"""The usual way: wait in the pool."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Generic, TypeVar

from experiments.concurrency.gate_before_pool.optimized import Waits

R = TypeVar("R")


class PlainPool(Generic[R]):
    """The pool's own queue does what a gate would do."""

    def __init__(
        self,
        acquire: Callable[[], Awaitable[R]],
        release: Callable[[R], object],
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._acquire, self._release, self._clock = acquire, release, clock
        self.waits = Waits()

    @asynccontextmanager
    async def lease(self) -> AsyncIterator[R]:
        arrived = self._clock()
        resource = await self._acquire()
        self.waits.pool += self._clock() - arrived
        try:
            yield resource
        finally:
            self._release(resource)
