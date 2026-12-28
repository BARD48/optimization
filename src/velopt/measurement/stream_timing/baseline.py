"""The usual way: one duration for each stream, whatever happened to it on the way."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Iterator
from typing import TypeVar

T = TypeVar("T")


class TotalTimer:
    """``seconds`` has one entry for every stream, complete or not."""

    def __init__(self, *, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock = clock
        self.seconds: list[float] = []

    def timed(self, stream: Iterable[T]) -> Iterator[T]:
        start = self._clock()
        try:
            yield from stream
        finally:
            self.seconds.append(self._clock() - start)
