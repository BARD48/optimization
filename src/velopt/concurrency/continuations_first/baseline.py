"""The usual way: a semaphore with one bounded queue in front of it, for every step alike."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Self

from velopt.concurrency.continuations_first.optimized import GateFull


class OneQueueGate:
    """At most ``slots`` steps run and ``max_waiting`` wait. One more is refused."""

    def __init__(self, slots: int, max_waiting: int) -> None:
        self._slots = asyncio.Semaphore(slots)
        self._max_waiting = max_waiting
        self._waiting = 0

    @contextmanager
    def admit(self) -> Iterator[Self]:
        """Any job may begin; whether it can go on is decided at each step."""
        yield self

    @asynccontextmanager
    async def step(self) -> AsyncIterator[None]:
        if self._slots.locked() and self._waiting >= self._max_waiting:
            raise GateFull(f"{self._max_waiting} steps wait already")
        self._waiting += 1
        try:
            await self._slots.acquire()
        finally:
            self._waiting -= 1
        try:
            yield
        finally:
            self._slots.release()
