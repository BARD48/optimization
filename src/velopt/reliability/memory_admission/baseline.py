"""The usual way: a fixed number of jobs at a time, whatever each of them weighs."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class JobLimit:
    """A semaphore. It adds up the bytes only to report them; they decide nothing."""

    def __init__(self, jobs: int) -> None:
        self._slots = asyncio.Semaphore(jobs)
        self.used = 0
        self.peak = 0

    @asynccontextmanager
    async def reserve(self, amount: int) -> AsyncIterator[None]:
        async with self._slots:
            self.used += amount
            self.peak = max(self.peak, self.used)
            try:
                yield
            finally:
                self.used -= amount
