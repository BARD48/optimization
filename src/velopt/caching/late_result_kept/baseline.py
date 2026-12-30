"""The usual way: when the caller's time is over, the work is cancelled with it."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Hashable
from typing import Any, Generic, TypeVar

T = TypeVar("T")
F = TypeVar("F")


class CancelOnTimeout(Generic[T]):
    """Results that came in time are kept; the others are lost."""

    def __init__(self) -> None:
        self._kept: dict[Any, T] = {}

    async def get(
        self,
        key: Hashable,
        work: Callable[[], Awaitable[T]],
        *,
        scope: Hashable,
        patience: float,
        fallback: F,
    ) -> T | F:
        place = (scope, key)
        if place not in self._kept:
            try:
                async with asyncio.timeout(patience):
                    self._kept[place] = await work()
            except TimeoutError:
                return fallback
        return self._kept[place]

    async def aclose(self) -> None:
        self._kept.clear()
