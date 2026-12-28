"""The usual way: every watcher has a timer of its own and asks the source itself."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Generic, Self, TypeVar

from velopt.concurrency.shared_poll.optimized import PollFailed

T = TypeVar("T")


class OwnPoller(Generic[T]):
    """Nothing is shared between the watchers."""

    def __init__(
        self,
        poll: Callable[[], Awaitable[T]],
        interval: float,
        *,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        self._poll, self._interval, self._sleep = poll, interval, sleep

    @asynccontextmanager
    async def watch(self) -> AsyncIterator[OwnWatch[T]]:
        yield OwnWatch(self)


class OwnWatch(Generic[T]):
    def __init__(self, poller: OwnPoller[T]) -> None:
        self._poller = poller
        self._first = True

    async def next(self) -> T:
        """Wait for the interval, except before the first poll, and ask the source."""
        if not self._first:
            await self._poller._sleep(self._poller._interval)
        self._first = False
        try:
            return await self._poller._poll()
        except Exception as error:
            raise PollFailed(f"{type(error).__name__}: {error}") from error

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> T:
        return await self.next()
