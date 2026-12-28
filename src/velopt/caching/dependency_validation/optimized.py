"""Serve a cached answer only while everything it was made from is unchanged.

An expiry time is a guess: too long, and answers are out of date; too short, and good ones are
thrown away. Here each entry remembers what it has read, and a log of changes says whether any of
that has changed since the reading began.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable, Iterable
from typing import Any, Generic, TypeVar

V = TypeVar("V")


class _Scope:
    def __init__(self) -> None:
        self.sequence = 0  # grows by one with each change
        self.oldest_known = 0  # changes up to here may have been forgotten
        self.items: dict[Hashable, tuple[int, frozenset[Hashable]]] = {}  # last change, topics
        self.topics: dict[Hashable, int] = {}  # last change of any item of the topic
        self.tombstones: OrderedDict[Hashable, float] = OrderedDict()  # deleted item -> when


class ChangeLog:
    """When which item of a scope was changed last, in memory.

    A scope is whatever changes independently: a tenant, a project. ``topics`` name the sets an
    item belongs to ("orders of customer 7"), so that a **new** item can be noticed by an answer
    that has read the whole set. A deleted item leaves a tombstone for ``retention`` seconds. After
    that it is forgotten, and entries that are older than the forgotten change cannot be verified
    any more, so they count as changed. Thread-safe.
    """

    def __init__(
        self, *, retention: float = 3600, clock: Callable[[], float] = time.monotonic
    ) -> None:
        if not retention > 0:
            raise ValueError("retention must be above 0")
        self._retention = retention
        self._clock = clock
        self._lock = threading.Lock()
        self._scopes: dict[Hashable, _Scope] = {}

    def record(
        self,
        scope: Hashable,
        item: Hashable,
        *,
        topics: Iterable[Hashable] = (),
        deleted: bool = False,
    ) -> int:
        """Note that ``item`` was created, changed or deleted; call it after the change is visible.

        ``topics`` are all sets the item belongs to now. Those it belonged to before are touched as
        well, so an item that moves from one set to another is noticed in both.
        """
        now, wanted = self._clock(), frozenset(topics)
        with self._lock:
            state = self._scopes.setdefault(scope, _Scope())
            state.sequence += 1
            _, before = state.items.get(item, (0, frozenset()))
            for topic in before | wanted:
                state.topics[topic] = state.sequence
            state.items[item] = (state.sequence, frozenset() if deleted else wanted)
            state.tombstones.pop(item, None)
            if deleted:
                state.tombstones[item] = now
            while state.tombstones:
                oldest, since = next(iter(state.tombstones.items()))
                if now - since < self._retention:
                    break
                del state.tombstones[oldest]
                state.oldest_known = max(state.oldest_known, state.items.pop(oldest)[0])
            return state.sequence

    def sequence(self, scope: Hashable) -> int:
        """The number of the latest change in ``scope``; 0 if there was none."""
        state = self._scopes.get(scope)
        return 0 if state is None else state.sequence

    def unchanged_since(
        self,
        scope: Hashable,
        sequence: int,
        items: Iterable[Hashable],
        topics: Iterable[Hashable],
    ) -> int | None:
        """The present sequence if none of these changed after ``sequence``, otherwise ``None``."""
        with self._lock:
            state = self._scopes.get(scope)
            if state is None:
                return 0 if sequence == 0 else None
            if state.sequence == sequence:
                return sequence
            if sequence < state.oldest_known or sequence > state.sequence:
                return None
            unknown = (0, frozenset[Hashable]())
            if any(state.items.get(item, unknown)[0] > sequence for item in items):
                return None
            if any(state.topics.get(topic, 0) > sequence for topic in topics):
                return None
            return state.sequence


class Reads:
    """Handed to a computation, which reports here what its answer depends on."""

    def __init__(self) -> None:
        self.items: set[Hashable] = set()
        self.topics: set[Hashable] = set()

    def item(self, item: Hashable) -> None:
        """The answer depends on this item, also if it does not exist."""
        self.items.add(item)

    def topic(self, topic: Hashable) -> None:
        """The answer depends on which items belong to this set, and on their content."""
        self.topics.add(topic)


class DependencyCache(Generic[V]):
    """At most ``max_entries`` answers, each checked against ``log`` before it is served.

    ``log`` is a :class:`ChangeLog` or anything with its methods ``sequence`` and
    ``unchanged_since``, for example over a table of versions. Thread-safe; computations run
    outside the lock, so two callers that miss at the same time both compute.
    """

    def __init__(self, log: ChangeLog, *, max_entries: int = 10_000) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._log = log
        self._max_entries = max_entries
        self._lock = threading.RLock()
        self._entries: OrderedDict[tuple[Hashable, Hashable], tuple[V, int, Reads]] = OrderedDict()
        self._counts = {"hits": 0, "misses": 0, "changed": 0}

    def get(self, scope: Hashable, key: Hashable, compute: Callable[[Reads], V]) -> V:
        """The stored answer if nothing it depends on has changed, otherwise ``compute(reads)``.

        ``compute`` must report **every** item and set it looks at. An exception reaches the caller
        and nothing is stored.
        """
        place = (scope, key)
        with self._lock:
            entry = self._entries.get(place)
        if entry is not None:
            value, checked, reads = entry
            current = self._log.unchanged_since(scope, checked, reads.items, reads.topics)
            if current is not None:
                with self._lock:
                    self._counts["hits"] += 1
                    if self._entries.get(place) is entry:
                        # Valid up to here, so the next check has less to look at.
                        self._entries[place] = (value, current, reads)
                        self._entries.move_to_end(place)
                return value
        # Before anything is read: a change during the computation then has a higher number.
        began, reads = self._log.sequence(scope), Reads()
        value = compute(reads)
        with self._lock:
            self._counts["misses"] += 1
            self._counts["changed"] += entry is not None
            present = self._entries.get(place)
            if present is None or present[1] <= began:
                self._entries[place] = (value, began, reads)
                self._entries.move_to_end(place)
                if len(self._entries) > self._max_entries:
                    self._entries.popitem(last=False)
        return value

    def stats(self) -> dict[str, Any]:
        """Entries now; hits, misses and, among the misses, entries that were found changed."""
        with self._lock:
            return {"entries": len(self._entries), **self._counts}
