"""The usual pool: a queue of members that says nothing about who waited for it."""

from __future__ import annotations

import queue
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Generic, TypeVar

from velopt.measurement.wait_histogram.optimized import PoolTimeout

T = TypeVar("T")


class Pool(Generic[T]):
    """Creates all members at once and lends them out."""

    def __init__(self, create: Callable[[], T], size: int) -> None:
        self._free: queue.LifoQueue[T] = queue.LifoQueue()
        for _ in range(size):
            self._free.put(create())

    @contextmanager
    def member(self, timeout: float | None = None) -> Iterator[T]:
        try:
            item = self._free.get(timeout=timeout)
        except queue.Empty:
            raise PoolTimeout("no member was free in time") from None
        try:
            yield item
        finally:
            self._free.put(item)
