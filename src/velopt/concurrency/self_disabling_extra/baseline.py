"""The usual way: the extra is always on, however slow the service is."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Hashable
from typing import Generic, TypeVar

T = TypeVar("T")


class AlwaysExtra:
    """One extra at a time for each view, none after the final value, and no look at the clock."""

    def view(self, target: Hashable, show: Callable[[T], object]) -> AlwaysView[T]:
        return AlwaysView(show)


class AlwaysView(Generic[T]):
    def __init__(self, show: Callable[[T], object]) -> None:
        self._show = show
        self._extra: asyncio.Task[None] | None = None

    def offer(self, extra: Callable[[], Awaitable[T]]) -> bool:
        if self._extra is not None and not self._extra.done():
            return False

        async def run() -> None:
            self._show(await extra())

        self._extra = asyncio.ensure_future(run())
        return True

    async def finish(self, main: Callable[[], Awaitable[T]]) -> T:
        try:
            result = await main()
        finally:
            if self._extra is not None:
                self._extra.cancel()
        self._show(result)
        return result
