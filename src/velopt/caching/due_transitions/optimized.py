"""Make the passing of a date an event, so that caches notice it like any other change.

An offer begins on the first of May. Nobody writes anything at that moment, so a cache that is
emptied by writes goes on to show the offer as not yet valid. This clock knows all dates to come
and reports each of them once when it is reached.
"""

from __future__ import annotations

import heapq
import math
import threading
import time
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from typing import Generic, TypeVar

I = TypeVar("I", bound=Hashable)  # noqa: E741


@dataclass(frozen=True)
class Transition(Generic[I]):
    """``item`` has a date at the instant ``at``, and that instant is over."""

    item: I
    at: float


class TransitionClock(Generic[I]):
    """Reports the dates of any number of items when they are reached.

    ``on_due(transitions, position)`` is called with everything that has become due, the earliest
    first, in **one** call: typically it raises a version number that the cache keys contain.
    ``position`` is the instant up to which all dates are done. Store it together with that change,
    in the same transaction if there is one, and pass the stored value as ``position`` after a
    restart. Then dates that passed in between are caught up with, and none is reported twice.

    Instants are seconds since the epoch, as ``time.time`` and ``datetime.timestamp`` give them.
    Every method may be called from any thread. ``on_due`` runs under a lock and may call the
    clock itself.
    """

    def __init__(
        self,
        on_due: Callable[[list[Transition[I]], float], object],
        *,
        position: float | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._on_due = on_due
        self._clock = clock
        self._position = clock() if position is None else position
        if not math.isfinite(self._position):
            raise ValueError("position must be a finite number of seconds")
        self._lock = threading.RLock()
        self._dates: dict[I, frozenset[float]] = {}
        self._valid = 0  # how many dates there are altogether
        self._queue: list[tuple[float, int, I]] = []  # also holds dates that are not valid any more
        self._serial = 0

    @property
    def position(self) -> float:
        """All dates up to this instant are done."""
        return self._position

    def schedule(self, item: I, dates: Iterable[float | None]) -> None:
        """Set the dates of ``item``; they replace the ones it had. ``None`` means no date.

        Dates at or before :attr:`position` are not reported. After a restart they are done
        already, and at any other time the caller is just writing them, and that write is a change
        of its own that the caches must be told of. A date between the position and now is reported
        by the next tick.
        """
        wanted = frozenset(float(date) for date in dates if date is not None)
        if not all(map(math.isfinite, wanted)):
            raise ValueError("a date must be a finite number of seconds")
        with self._lock:
            ahead = frozenset(date for date in wanted if date > self._position)
            before = self._dates.pop(item, frozenset())
            if ahead:
                self._dates[item] = ahead
            self._valid += len(ahead) - len(before)
            for date in ahead - before:
                self._serial += 1
                heapq.heappush(self._queue, (date, self._serial, item))
            if len(self._queue) > 2 * self._valid + 64:
                pairs = ((date, item) for item, dates in self._dates.items() for date in dates)
                self._queue = [(date, serial, item) for serial, (date, item) in enumerate(pairs)]
                self._serial = len(self._queue)
                heapq.heapify(self._queue)

    def remove(self, item: I) -> None:
        """Forget the dates of ``item``, which may be unknown."""
        self.schedule(item, ())

    def next_due(self) -> float | None:
        """The instant of the next date, or ``None`` if there is none."""
        with self._lock:
            while self._queue:
                date, _, item = self._queue[0]
                if date in self._dates.get(item, ()):
                    return date
                heapq.heappop(self._queue)
            return None

    def tick(self) -> int:
        """Report what is due by now; returns how many dates that were.

        If ``on_due`` raises, the exception is passed on, nothing counts as done, and the next call
        reports the same dates again. If the system clock was set back, nothing happens until it
        has passed the next date again.
        """
        with self._lock:
            now = self._clock()
            due: dict[Transition[I], None] = {}  # an item may have stood twice in the queue
            taken = []
            while (date := self.next_due()) is not None and date <= now:
                entry = heapq.heappop(self._queue)
                taken.append(entry)
                due[Transition(entry[2], date)] = None
            if not due:
                return 0
            before, self._position = self._position, now
            try:
                self._on_due(list(due), now)
            except BaseException:
                self._position = before
                for entry in taken:
                    heapq.heappush(self._queue, entry)
                raise
            for item in {done.item for done in due}:
                dates = self._dates.pop(item, frozenset())
                left = frozenset(date for date in dates if date > now)
                self._valid -= len(dates) - len(left)
                if left:
                    self._dates[item] = left
            return len(due)
