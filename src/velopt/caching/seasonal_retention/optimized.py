"""Remember at which time of a period an item is used, and value it when that time comes near.

Every Monday morning the same reports are read. Whatever goes by the last use alone has given them
up by then. A few small counters for each item are enough to see the pattern.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable, Mapping
from itertools import accumulate
from operator import mul
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)

_FULL = 255


class SeasonalCounts(Generic[K]):
    """Counts uses in ``slots`` parts of a period, for up to ``max_items`` items.

    ``slot(now)`` turns the time into the number of the present part, 0 to ``slots - 1``, for
    example the hour of the day. Each item costs one byte for each part. When a byte is full, all
    counts of the item are halved, so old habits fade when new ones appear. If there are too many
    items, the one that was used longest ago is forgotten. Thread-safe.
    """

    def __init__(
        self,
        slots: int,
        slot: Callable[[float], int],
        *,
        max_items: int = 10_000,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if slots < 2 or max_items < 1:
            raise ValueError("slots must be at least 2 and max_items at least 1")
        self._slots = slots
        self._slot = slot
        self._max_items = max_items
        self._clock = clock
        self._lock = threading.Lock()
        self._counts: OrderedDict[K, bytearray] = OrderedDict()
        self._lowest: dict[K, int] = {}  # worked out when needed, until the next use
        # A use in the present part weighs ``slots``, one in the next part one less, and so on.
        self._weights = range(slots, 0, -1)

    def used(self, item: K) -> None:
        """Count one use of ``item`` in the present part of the period."""
        now = self._part(self._clock())
        with self._lock:
            counts = self._counts.get(item)
            if counts is None:
                counts = self._counts[item] = bytearray(self._slots)
                if len(self._counts) > self._max_items:
                    forgotten, _ = self._counts.popitem(last=False)
                    self._lowest.pop(forgotten, None)
            else:
                self._counts.move_to_end(item)
                self._lowest.pop(item, None)
            if counts[now] == _FULL:
                counts[:] = bytes(count // 2 for count in counts)
            counts[now] += 1

    def priority(self, item: K) -> float:
        """How near the usual time of ``item`` is, from 0 to less than 1.

        0 is neutral: an unknown item, one that is used at all times alike, or one whose time has
        just passed. The value rises evenly until the usual time is there. It stays lower for items
        with few uses, because one use is not a habit.
        """
        now = self._part(self._clock())
        with self._lock:
            return self._priority(item, now)

    def ranked(self, last_used: Mapping[K, float], half_life: float) -> list[K]:
        """The items, those that are most worth keeping first.

        ``last_used`` tells when each was used, in the units of the clock. An item starts with a
        worth of 1 that halves every ``half_life``; its :meth:`priority` is added. So one whose
        usual time has come counts about as much as one that was used just now.
        """
        if half_life <= 0:
            raise ValueError("half_life must be positive")
        now = self._clock()
        part = self._part(now)
        with self._lock:
            worth = {
                item: (0.5 ** (max(0.0, now - last) / half_life) + self._priority(item, part), last)
                for item, last in last_used.items()
            }
        return sorted(worth, key=worth.__getitem__, reverse=True)

    def __len__(self) -> int:
        """How many items are known."""
        return len(self._counts)

    def _part(self, now: float) -> int:
        part = self._slot(now)
        if not 0 <= part < self._slots:
            raise ValueError(f"slot returned {part}, not a number from 0 to {self._slots - 1}")
        return part

    def _priority(self, item: K, now: int) -> float:
        counts = self._counts.get(item)
        if counts is None:
            return 0.0
        uses = sum(counts)
        if (lowest := self._lowest.get(item)) is None:
            # The sum as it is in each part: one part later, every use is one step nearer, and
            # those of the part that ended are farthest away.
            steps = (uses - self._slots * count for count in counts)
            lowest = min(accumulate(steps, initial=sum(map(mul, counts, self._weights))))
            self._lowest[item] = lowest
        near = sum(map(mul, counts[now:] + counts[:now], self._weights))
        # What counts is how much it is above its lowest value: for an item without a habit it is
        # the same in every part.
        return (near - lowest) / (self._slots * (uses + 2))
