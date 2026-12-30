"""The safe usual way: reserve the worst case of a job before it starts."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class WorstCaseBudget:
    """``memory // job_limit`` jobs at a time (at least one), each charged ``job_limit``."""

    def __init__(self, memory: int, *, job_limit: int) -> None:
        if memory < 1 or job_limit < 1:
            raise ValueError("memory and job_limit must be at least 1 byte")
        self.job_limit = job_limit
        self.used = 0
        self.peak = 0
        self._free = asyncio.Semaphore(max(1, memory // job_limit))

    @asynccontextmanager
    async def job(self) -> AsyncIterator[None]:
        async with self._free:
            self.used += self.job_limit
            self.peak = max(self.peak, self.used)
            try:
                yield
            finally:
                self.used -= self.job_limit
