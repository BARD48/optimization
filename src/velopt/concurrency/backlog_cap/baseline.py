"""The usual way: a queue that takes everything; only the running work is limited."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable

from velopt.concurrency.backlog_cap.optimized import Offer, Waiting


class OpenQueue:
    def __init__(self, *, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._items: deque[tuple[Waiting, float | None]] = deque()
        self._next = 0

    def offer(self, work_class: str, payload: str, *, ttl: float | None = None) -> Offer:
        ahead = sum(item.work_class == work_class for item, _ in self._items)
        self._next += 1
        end = None if ttl is None else self._clock() + ttl
        self._items.append((Waiting(self._next, work_class, payload), end))
        return Offer(True, ahead, self._next)

    def take(self) -> Waiting | None:
        """Expired items are found only when their turn comes."""
        while self._items:
            item, end = self._items.popleft()
            if end is None or end > self._clock():
                return item
        return None

    def waiting(self) -> int:
        return len(self._items)
