"""The usual way: everybody waits for the preferred path; the alternative is only for errors."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, Generic, TypeVar

from velopt.concurrency.overflow_route.optimized import RouteCounts

T = TypeVar("T")


class QueueForPreferred(Generic[T]):
    """A semaphore in front of the preferred way, and the other way after a failure."""

    def __init__(
        self,
        preferred: Callable[..., Awaitable[T]],
        alternative: Callable[..., Awaitable[T]],
        *,
        running: int,
        errors: tuple[type[Exception], ...] = (Exception,),
    ) -> None:
        self.counts = RouteCounts()
        self._preferred, self._alternative, self._errors = preferred, alternative, errors
        self._places = asyncio.Semaphore(running)

    async def __call__(self, *args: Any, **kwargs: Any) -> T:
        async with self._places:
            self.counts.preferred += 1
            try:
                return await self._preferred(*args, **kwargs)
            except self._errors:
                self.counts.failed += 1
        return await self._alternative(*args, **kwargs)
