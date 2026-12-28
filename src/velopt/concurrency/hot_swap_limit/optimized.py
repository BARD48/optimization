"""A semaphore whose size can be changed while it is in use."""

from __future__ import annotations

import asyncio
from collections import deque
from contextlib import suppress


class SwappableLimit:
    """``async with limit:`` lets at most ``limit.limit`` blocks run at a time.

    :meth:`resize` takes effect at once. More places wake waiting tasks. Fewer places stop nobody:
    running blocks go on to their end, and nobody enters until few enough are left. Waiting tasks
    enter in the order in which they came.

    For one event loop. From another thread use ``loop.call_soon_threadsafe(limit.resize, n)``.
    """

    def __init__(self, limit: int) -> None:
        self._limit = self._checked(limit)
        self._running = 0
        self._line: deque[asyncio.Future[None]] = deque()

    @staticmethod
    def _checked(limit: int) -> int:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        return limit

    @property
    def limit(self) -> int:
        return self._limit

    @property
    def running(self) -> int:
        """Blocks that are running now. After a decrease this can be above the limit for a while."""
        return self._running

    @property
    def waiting(self) -> int:
        return len(self._line)

    def resize(self, limit: int) -> None:
        """Change the limit. ``ValueError`` below 1; the old limit then stays."""
        self._limit = self._checked(limit)
        self._admit()

    async def acquire(self) -> None:
        """Wait for a place. A cancelled wait takes none."""
        if self._running < self._limit and not self._line:
            self._running += 1
            return
        turn = asyncio.get_running_loop().create_future()
        self._line.append(turn)
        try:
            await turn
        except asyncio.CancelledError:
            if turn.done() and not turn.cancelled():
                self._running -= 1  # the place came together with the cancellation
            else:
                with suppress(ValueError):
                    self._line.remove(turn)
            self._admit()
            raise

    def release(self) -> None:
        """Give a place back. ``RuntimeError`` if none is taken."""
        if self._running < 1:
            raise RuntimeError("released more often than acquired")
        self._running -= 1
        self._admit()

    def _admit(self) -> None:
        while self._line and self._running < self._limit:
            turn = self._line.popleft()
            if not turn.done():
                self._running += 1
                turn.set_result(None)

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, *_: object) -> None:
        self.release()
