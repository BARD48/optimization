"""A cache that changes its layout without losing its content.

A new key format or a new entry layout makes every old entry unreachable at once: the cache is
empty at the moment the new version starts. Here a miss in the new place looks into the old one,
converts what it finds, stores it in the new layout and drops the old entry. What is used moves
over; the rest is given up when room is needed or when the migration ends.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable, MutableMapping
from typing import Any, Generic, TypeVar

K = TypeVar("K", bound=Hashable)
P = TypeVar("P", bound=Hashable)
N = TypeVar("N")


class LayoutMigration(Generic[K, P, N]):
    """A cache in a new layout that still finds the entries of the old one.

    ``new`` and ``old`` are mappings: dictionaries, or adapters for files or a database. Nobody
    else may change them. ``old_key(key)`` names the place of an entry in the old layout, or is
    ``None`` if it had none. ``convert(key, entry)`` returns the entry in the new layout, or
    ``None`` if the old one does not surely mean the same. An exception from it means that the
    entry is damaged. Both are misses; a damaged entry is also removed.

    ``budget`` limits the sum of ``weigh(entry)`` over both places: bytes with ``len``, a number of
    entries with ``lambda entry: 1``. When room is needed, old entries go first, then the new ones
    not used for longest. The old place is read and emptied, never written.

    The migration ends when ``clock()`` reaches ``until`` (seconds since 1970 by default), when the
    old place is empty, or after ``quiet_after`` misses in a row without a hit there. What is left
    of the old entries is then removed.

    Every method may be called from any thread. ``convert`` runs outside the lock.
    """

    def __init__(
        self,
        new: MutableMapping[K, N],
        old: MutableMapping[P, Any],
        *,
        old_key: Callable[[K], P | None],
        convert: Callable[[K, Any], N | None],
        budget: int,
        weigh: Callable[[Any], int] = len,
        until: float = float("inf"),
        quiet_after: int = 10_000,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if budget < 1 or quiet_after < 1:
            raise ValueError("budget and quiet_after must be at least 1")
        if new is old:
            raise ValueError("the new and the old place must be two mappings")
        self._new, self._old = new, old
        self._old_key, self._convert = old_key, convert
        self._budget, self._weigh = budget, weigh
        self._until, self._quiet_after, self._clock = until, quiet_after, clock
        self._lock = threading.RLock()
        self._new_weights = OrderedDict((key, weigh(entry)) for key, entry in new.items())
        self._old_weights = OrderedDict((place, weigh(entry)) for place, entry in old.items())
        self._weight = sum(self._new_weights.values()) + sum(self._old_weights.values())
        self._quiet = 0
        self._counts = {"hits": 0, "carried_over": 0, "misses": 0, "not_the_same": 0, "damaged": 0}
        self._make_room(0)

    @property
    def active(self) -> bool:
        """Whether a miss still looks into the old place."""
        with self._lock:
            if self._old_weights and (
                self._clock() >= self._until or self._quiet >= self._quiet_after
            ):
                self._weight -= sum(self._old_weights.values())
                self._old_weights.clear()
                self._old.clear()
            return bool(self._old_weights)

    @property
    def weight(self) -> int:
        """What both places hold together; never above ``budget``."""
        with self._lock:
            return self._weight

    def stats(self) -> dict[str, int]:
        """Counts since the start. ``not_the_same`` and ``damaged`` are contained in ``misses``."""
        with self._lock:
            return dict(self._counts)

    def get(self, key: K) -> N | None:
        """The entry in the new layout, or ``None``; then compute it and call :meth:`set`."""
        with self._lock:
            if key in self._new_weights:
                return self._hit(key)
            place = self._old_key(key) if self.active else None
            if place is None or place not in self._old_weights:
                self._miss()
                return None
        entry, reason = None, "not_the_same"
        try:
            entry = self._convert(key, self._old[place])
        except Exception:
            reason = "damaged"
        with self._lock:
            if key in self._new_weights:  # set or carried over by another thread meanwhile
                return self._hit(key)
            if entry is None:
                if reason == "damaged":
                    self._drop_old(place)
                self._miss(reason)
                return None
            self._quiet = 0
            self._counts["carried_over"] += 1
            if place in self._old_weights:  # otherwise it was deleted, and must stay so
                self._drop_old(place)
                self._store(key, entry)
            return entry

    def set(self, key: K, entry: N) -> None:
        """Store a computed entry. Its old counterpart is removed: it must never come back."""
        with self._lock:
            self.delete(key)
            self._store(key, entry)

    def delete(self, key: K) -> None:
        """Forget ``key`` in both places."""
        with self._lock:
            self._drop_new(key)
            place = self._old_key(key) if self._old_weights else None
            if place is not None:
                self._drop_old(place)

    def _hit(self, key: K) -> N:
        self._new_weights.move_to_end(key)
        self._counts["hits"] += 1
        return self._new[key]

    def _miss(self, reason: str = "") -> None:
        self._quiet += 1
        self._counts["misses"] += 1
        if reason:
            self._counts[reason] += 1

    def _store(self, key: K, entry: N) -> None:
        weight = self._weigh(entry)
        if weight <= self._budget:
            self._make_room(weight)
            self._new[key] = entry
            self._new_weights[key] = weight
            self._weight += weight

    def _make_room(self, weight: int) -> None:
        while self._weight + weight > self._budget:
            if self._old_weights:
                self._drop_old(next(iter(self._old_weights)))
            else:
                self._drop_new(next(iter(self._new_weights)))

    def _drop_new(self, key: K) -> None:
        if key in self._new_weights:
            self._weight -= self._new_weights.pop(key)
            self._new.pop(key, None)

    def _drop_old(self, place: P) -> None:
        if place in self._old_weights:
            self._weight -= self._old_weights.pop(place)
            self._old.pop(place, None)
