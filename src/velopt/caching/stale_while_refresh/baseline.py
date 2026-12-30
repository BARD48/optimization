"""The usual way: load again when the value has expired, while every caller waits."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Generic, TypeVar

T = TypeVar("T")


class ExpiringValue(Generic[T]):
    """One lifetime. A lock keeps the callers from loading several times."""

    def __init__(
        self,
        load: Callable[[], Awaitable[T]],
        *,
        max_age: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._load = load
        self._max_age = max_age
        self._clock = clock
        self._held: tuple[T, float] | None = None
        self._lock = asyncio.Lock()

    async def get(self) -> T:
        held = self._held
        if held is not None and self._clock() - held[1] < self._max_age:
            return held[0]
        async with self._lock:
            if self._held is None or self._clock() - self._held[1] >= self._max_age:
                began = self._clock()
                self._held = (await self._load(), began)
            return self._held[0]

    async def aclose(self) -> None:
        self._held = None
