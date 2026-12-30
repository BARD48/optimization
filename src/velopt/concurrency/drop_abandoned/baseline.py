"""The usual way: a plain queue. What is in it will be done."""

from __future__ import annotations

from queue import Queue
from typing import Generic, TypeVar

from velopt.concurrency.drop_abandoned.optimized import Counts

T = TypeVar("T")


class PlainQueue(Generic[T]):
    """``queue.Queue`` with the methods of the other one. The workers never learn who has left."""

    def __init__(self, max_waiting: int) -> None:
        self._entries: Queue[T] = Queue(max_waiting)
        self._put = self._taken = 0

    def __len__(self) -> int:
        return self._entries.qsize()

    @property
    def counts(self) -> Counts:
        return Counts(taken=self._taken)

    def put(self, item: T, *, keep: bool = False) -> int:
        self._entries.put_nowait(item)
        self._put += 1
        return self._put

    def abandon(self, ticket: int) -> bool:
        return False

    def get(self, timeout: float | None = None) -> T:
        item = self._entries.get(timeout != 0, timeout)
        self._taken += 1
        return item
