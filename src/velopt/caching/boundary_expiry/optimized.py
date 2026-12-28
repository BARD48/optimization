"""End a cached answer when the clock makes it wrong, not only when it gets old.

"Is the shop open?" changes at the opening hour although nobody writes anything. No change log can
announce that, and a lifetime runs past it. But the instant is known in advance, so an entry ends
at whatever comes first: its lifetime, or the next boundary among the things it depends on.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable, Iterable
from datetime import UTC, datetime, timedelta
from typing import Generic, TypeVar

V = TypeVar("V")


def _instant(moment: datetime) -> datetime:
    """The same instant in UTC.

    Two datetimes of one zone are compared, added and subtracted by their wall time, which is off
    by an hour around a change to or from daylight saving time. In UTC it is always right.
    """
    if moment.utcoffset() is None:
        raise ValueError(f"{moment!r} has no time zone, so it is not an instant")
    return moment.astimezone(UTC)


def expires_at(now: datetime, lifetime: timedelta, boundaries: Iterable[datetime]) -> datetime:
    """When an answer made at ``now`` ends, in UTC: it is good before that instant, not at it.

    A boundary up to and including ``now`` has already taken effect in the answer and is passed
    over. Every datetime needs a time zone, each may have its own; one without raises
    ``ValueError``.
    """
    if not lifetime > timedelta(0):
        raise ValueError("lifetime must be above 0")
    began = _instant(now)
    instants = (_instant(boundary) for boundary in boundaries)
    return min([began + lifetime, *(i for i in instants if i > began)])


class Ends:
    """Handed to a computation, which reports here the boundaries its answer depends on."""

    def __init__(self) -> None:
        self.boundaries: list[datetime] = []

    def at(self, boundary: datetime) -> None:
        """The answer may be another one from ``boundary`` on. Report as many as there are."""
        self.boundaries.append(_instant(boundary))


class BoundaryCache(Generic[V]):
    """At most ``max_entries`` answers, each until its lifetime or its first boundary is over.

    ``clock`` returns the present time as a datetime with a time zone. It is the system's wall
    clock, because boundaries are wall clock times. Thread-safe; computations run outside the
    lock, so two callers that miss at the same time both compute.
    """

    def __init__(
        self,
        lifetime: timedelta,
        *,
        max_entries: int = 10_000,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        if not lifetime > timedelta(0):
            raise ValueError("lifetime must be above 0")
        self._lifetime = lifetime
        self._max_entries = max_entries
        self._clock = clock
        self._lock = threading.RLock()
        self._entries: OrderedDict[Hashable, tuple[V, datetime]] = OrderedDict()
        self._computing: dict[Hashable, set[Ends]] = {}

    def get(self, key: Hashable, compute: Callable[[Ends], V]) -> V:
        """The stored answer if it still holds, otherwise ``compute(ends)``.

        ``compute`` must report every boundary that lies ahead of it. If one passes while it runs,
        its answer is returned but not kept. An exception reaches the caller; nothing is stored.
        """
        began = _instant(self._clock())
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None:
                if began < entry[1]:
                    self._entries.move_to_end(key)
                    return entry[0]
                del self._entries[key]
            ends = Ends()
            self._computing.setdefault(key, set()).add(ends)
        try:
            value = compute(ends)
        finally:
            with self._lock:
                running = self._computing.get(key, set())
                still_good = ends in running
                running.discard(ends)
                if not running:
                    self._computing.pop(key, None)
        end = expires_at(began, self._lifetime, ends.boundaries)
        with self._lock:
            if still_good and _instant(self._clock()) < end:
                self._entries[key] = (value, end)
                self._entries.move_to_end(key)
                if len(self._entries) > self._max_entries:
                    self._entries.popitem(last=False)
        return value

    def shorten(self, key: Hashable, boundary: datetime) -> None:
        """Something was added that the answer of ``key`` depends on from ``boundary`` on.

        The stored answer ends there if it would have lasted longer; it is never prolonged. If the
        boundary is not ahead, the answer goes at once. An answer that is being computed at this
        moment may have missed the addition, so the boundary holds for it as well.
        """
        instant = _instant(boundary)
        with self._lock:
            if instant <= _instant(self._clock()):
                self._computing.pop(key, None)  # what is being computed will not be kept
                self._entries.pop(key, None)
                return
            for ends in self._computing.get(key, ()):
                ends.at(instant)
            entry = self._entries.get(key)
            if entry is not None and instant < entry[1]:
                self._entries[key] = (entry[0], instant)

    def end_of(self, key: Hashable) -> datetime | None:
        """When the stored answer of ``key`` ends, in UTC, or ``None`` if there is none."""
        with self._lock:
            entry = self._entries.get(key)
            return None if entry is None or entry[1] <= _instant(self._clock()) else entry[1]

    def __len__(self) -> int:
        """Entries held, including those that have ended and were not asked for since."""
        return len(self._entries)
