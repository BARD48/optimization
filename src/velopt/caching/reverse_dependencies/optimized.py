"""A cache that is told about changes and finds the entries concerned without looking at the rest.

Checking the dependencies of an entry at each hit costs something for every hit, although changes
are rare. Here a map leads from each source to the entries made from it. A change drops these, and
a hit is a plain lookup.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Generic, NamedTuple, TypeVar

V = TypeVar("V")


class SourceLog:
    """Handed to a computation, which reports here what its value is made from."""

    def __init__(self) -> None:
        self.sources: set[Hashable] = set()
        #: One of the sources changed after it was reported, so the value may be a mixture.
        self.outdated = False

    def on(self, source: Hashable) -> None:
        """The value depends on ``source``, also if that does not exist yet.

        Report a source **before** reading it: a change that comes later is then noticed, and one
        that came earlier is seen by the reading.
        """
        self.sources.add(source)


class _Entry(NamedTuple, Generic[V]):
    value: V
    sources: frozenset[Hashable]


class DependentsIndex(Generic[V]):
    """At most ``max_entries`` values, each dropped as soon as one of its sources changes.

    Call :meth:`changed` for **every** change, after it has become visible; a change that nobody
    reports is never noticed here. The least recently used value goes first when there are too
    many. A value made from more than ``max_sources`` sources is returned but not kept.

    Thread-safe. Computations run outside the lock, so two callers that miss at the same time both
    compute.
    """

    def __init__(self, *, max_entries: int = 10_000, max_sources: int = 1000) -> None:
        if max_entries < 1 or max_sources < 1:
            raise ValueError("max_entries and max_sources must be at least 1")
        self._max_entries = max_entries
        self._max_sources = max_sources
        self._lock = threading.RLock()
        self._entries: OrderedDict[Hashable, _Entry[V]] = OrderedDict()
        self._dependents: dict[Hashable, set[Hashable]] = {}  # source -> keys made from it
        self._running: dict[SourceLog, Hashable] = {}  # computations at this moment, and their key
        self._counts = {"hits": 0, "misses": 0, "dropped": 0, "outdated": 0}

    def get(self, key: Hashable, compute: Callable[[SourceLog], V]) -> V:
        """The stored value, or ``compute(log)``, which must report every source it reads.

        If one of the sources changes while it runs, its value is returned but not kept. An
        exception reaches the caller, and nothing is stored.
        """
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None:
                self._entries.move_to_end(key)
                self._counts["hits"] += 1
                return entry.value
            log = SourceLog()
            self._running[log] = key
        try:
            value = compute(log)
        except BaseException:
            with self._lock:
                del self._running[log]
            raise
        with self._lock:
            del self._running[log]
            self._counts["misses"] += 1
            if log.outdated:
                self._counts["outdated"] += 1
            elif len(log.sources) <= self._max_sources:
                self._unlink(key)
                self._entries[key] = _Entry(value, frozenset(log.sources))
                for source in log.sources:
                    self._dependents.setdefault(source, set()).add(key)
                if len(self._entries) > self._max_entries:
                    self._unlink(next(iter(self._entries)))
        return value

    def changed(self, source: Hashable) -> int:
        """Drop everything made from ``source``; returns how many values that were."""
        with self._lock:
            for log in self._running:
                if source in log.sources:
                    log.outdated = True
            keys = list(self._dependents.get(source, ()))
            for key in keys:
                self._unlink(key)
            self._counts["dropped"] += len(keys)
            return len(keys)

    def forget(self, key: Hashable) -> bool:
        """Drop the value of ``key``; returns whether there was one.

        One that is being computed at this moment will not be stored.
        """
        with self._lock:
            for log, computed in self._running.items():
                if computed == key:
                    log.outdated = True
            return self._unlink(key)

    def stats(self) -> dict[str, int]:
        """Entries and sources known now; hits, misses, values dropped by a change, and values that
        were outdated before they were complete."""
        with self._lock:
            sizes = {"entries": len(self._entries), "sources": len(self._dependents)}
            return sizes | self._counts

    def _unlink(self, key: Hashable) -> bool:
        """Take an entry out of both directions."""
        entry = self._entries.pop(key, None)
        if entry is None:
            return False
        for source in entry.sources:
            keys = self._dependents[source]
            keys.discard(key)
            if not keys:
                del self._dependents[source]
        return True
