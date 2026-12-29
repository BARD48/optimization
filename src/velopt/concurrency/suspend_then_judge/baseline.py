"""The usual way: the output goes on until a reliable judgement says to cancel it."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterable, Awaitable, Callable
from contextlib import suppress
from typing import Generic, TypeVar

E = TypeVar("E")
T = TypeVar("T")


class CancelWhenJudged(Generic[E]):
    """The same ``signal`` and ``deliver``, without suspending. It checks between items."""

    def __init__(self, judge: Callable[[E], Awaitable[bool]], *, limit: float = 1.0) -> None:
        self._judge, self._limit = judge, limit
        self._judging: asyncio.Task[None] | None = None
        self.cancelled = False

    def signal(self, evidence: E) -> bool:
        if self._judging is None or self._judging.done():
            self._judging = asyncio.get_running_loop().create_task(self._examine(evidence))
        return False

    async def _examine(self, evidence: E) -> None:
        with suppress(Exception):
            async with asyncio.timeout(self._limit):
                if await self._judge(evidence) is True:
                    self.cancelled = True

    async def deliver(self, source: AsyncIterable[T]) -> AsyncGenerator[T, None]:
        try:
            async for item in source:
                if self.cancelled:
                    return
                yield item
        finally:
            if self._judging is not None:
                self._judging.cancel()
                await asyncio.wait([self._judging])
