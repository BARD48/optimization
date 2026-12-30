"""The simple way: a counter, and a wake-up for the first in line."""

from __future__ import annotations

import asyncio
from collections import deque


class CountingSemaphore:
    """Correct about the limit, not about the order: a woken task has to try its luck again."""

    def __init__(self, slots: int) -> None:
        self._free = slots
        self._line: deque[asyncio.Future[None]] = deque()

    async def acquire(self) -> None:
        while self._free == 0:
            turn: asyncio.Future[None] = asyncio.get_running_loop().create_future()
            self._line.append(turn)
            try:
                await turn
            except BaseException:
                if turn.done() and not turn.cancelled():
                    self._wake()
                raise
        self._free -= 1

    def release(self) -> None:
        self._free += 1
        self._wake()

    def _wake(self) -> None:
        while self._line and self._free:
            turn = self._line.popleft()
            if not turn.done():
                turn.set_result(None)
                return

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, *_: object) -> None:
        self.release()
