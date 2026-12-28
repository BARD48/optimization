"""The usual way: a lock around every call, made from whatever thread the caller is in."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
T = TypeVar("T")


class LockedCalls:
    """Calls do not overlap, but the library sees many threads.

    A caller that is cancelled while ``open_`` runs in its helper thread never sees the opened
    thing, so nobody closes it.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()

    def __enter__(self) -> LockedCalls:
        return self

    def __exit__(self, *_: object) -> None:
        """Let a call that still runs finish."""
        with self._lock:
            return

    def call(self, function: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> T:
        with self._lock:
            return function(*args, **kwargs)

    async def call_async(self, function: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> T:
        return await asyncio.to_thread(self.call, function, *args, **kwargs)

    @contextmanager
    def opened(self, open_: Callable[[], T], close: Callable[[T], object]) -> Iterator[T]:
        thing = self.call(open_)
        try:
            yield thing
        finally:
            self.call(close, thing)

    @asynccontextmanager
    async def opened_async(
        self, open_: Callable[[], T], close: Callable[[T], object]
    ) -> AsyncIterator[T]:
        thing = await self.call_async(open_)
        try:
            yield thing
        finally:
            await self.call_async(close, thing)
