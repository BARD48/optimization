"""The usual way: every answer is good for a fixed time, whatever happens meanwhile."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Hashable
from datetime import UTC, datetime, timedelta
from typing import Generic, TypeVar

from velopt.caching.boundary_expiry.optimized import Ends

V = TypeVar("V")


class LifetimeCache(Generic[V]):
    """At most ``max_entries`` answers. The reported boundaries are not looked at."""

    def __init__(
        self,
        lifetime: timedelta,
        *,
        max_entries: int = 10_000,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._lifetime, self._max_entries, self._clock = lifetime, max_entries, clock
        self._entries: OrderedDict[Hashable, tuple[V, datetime]] = OrderedDict()

    def get(self, key: Hashable, compute: Callable[[Ends], V]) -> V:
        now = self._clock()
        entry = self._entries.get(key)
        if entry is not None and now < entry[1]:
            self._entries.move_to_end(key)
            return entry[0]
        value = compute(Ends())
        self._entries[key] = (value, now + self._lifetime)
        self._entries.move_to_end(key)
        if len(self._entries) > self._max_entries:
            self._entries.popitem(last=False)
        return value
