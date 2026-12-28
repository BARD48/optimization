"""The usual way: time every request on its own and look at the mean."""

from __future__ import annotations

import statistics
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


class RequestTimes:
    """Collects how long each awaited request took."""

    def __init__(self) -> None:
        self.seconds: list[float] = []

    async def timed(self, request: Callable[[], Awaitable[T]]) -> T:
        start = time.perf_counter()
        try:
            return await request()
        finally:
            self.seconds.append(time.perf_counter() - start)

    @property
    def mean(self) -> float:
        return statistics.fmean(self.seconds)
