"""A shared cache for results that were built from sources with restricted access.

Each entry knows the sources it was built from, and the ones that were held back from the caller it
was built for. A hit needs the same answer to the same question about rights: now, and for the
caller who asks now. In every other case the result is computed as if there were no cache.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Collection, Hashable, Iterable
from typing import Generic, NamedTuple, TypeVar

Caller = TypeVar("Caller")
V = TypeVar("V")
Source = TypeVar("Source", bound=Hashable)


class _Entry(NamedTuple):
    value: object
    used: frozenset[Hashable]
    withheld: frozenset[Hashable]


class SourceReads:
    """Handed to a computation: the only way for it to learn which sources it may use."""

    def __init__(self, allowed: Callable[[Collection[Hashable]], Collection[Hashable]]) -> None:
        self._allowed = allowed
        self.used: set[Hashable] = set()
        self.withheld: set[Hashable] = set()

    def readable(self, sources: Iterable[Source]) -> list[Source]:
        """Those of ``sources`` that the caller may read now, in their order.

        Name every source the result could depend on. The ones that are not returned must leave no
        trace in the result, not even in a count.
        """
        wanted = list(dict.fromkeys(sources))
        allowed = set(self._allowed(wanted)) if wanted else set()
        readable = [source for source in wanted if source in allowed]
        self.used.update(readable)
        self.withheld.update(source for source in wanted if source not in allowed)
        return readable


class GuardedCache(Generic[Caller, V]):
    """Up to ``max_keys`` keys, each with up to ``variants`` results for different rights.

    ``may_read(caller, sources)`` returns those of ``sources`` the caller may read at this moment.
    It is asked once for each lookup of a known key, for all sources together. A source that it
    does not know must not be in its answer, and then the entry is not used. Results with more than
    ``max_sources`` sources are not kept, so ``variants * max_sources`` bounds the size of a check.

    Whether something came from the cache is not told to the caller. Thread-safe; ``may_read`` and
    computations run outside the lock, so two callers that miss at the same time both compute.
    """

    def __init__(
        self,
        may_read: Callable[[Caller, Collection[Hashable]], Collection[Hashable]],
        *,
        max_keys: int = 10_000,
        variants: int = 4,
        max_sources: int = 200,
    ) -> None:
        if min(max_keys, variants, max_sources) < 1:
            raise ValueError("max_keys, variants and max_sources must be at least 1")
        self._may_read = may_read
        self._max_keys = max_keys
        self._variants = variants
        self._max_sources = max_sources
        self._lock = threading.RLock()
        self._entries: OrderedDict[Hashable, tuple[_Entry, ...]] = OrderedDict()
        self._counts = {"hits": 0, "misses": 0}

    def get(self, key: Hashable, caller: Caller, compute: Callable[[SourceReads], V]) -> V:
        """A result that this caller may see: a stored one, or else ``compute(reads)``.

        A stored result is used if the caller may read **all** sources it was built from and
        **none** of those that were held back when it was built. So the caller gets what a
        computation of their own would give, not less and not more. ``compute`` must take its
        sources from ``reads.readable`` alone. An exception of ``may_read`` or ``compute`` is
        passed on, and nothing is stored.
        """
        with self._lock:
            entries = self._entries.get(key, ())
        if entries:
            concerned = frozenset().union(*(entry.used | entry.withheld for entry in entries))
            allowed = set(self._may_read(caller, concerned)) if concerned else set()
            for entry in entries:
                if entry.used <= allowed and entry.withheld.isdisjoint(allowed):
                    with self._lock:
                        self._counts["hits"] += 1
                        if key in self._entries:
                            self._entries.move_to_end(key)
                    return entry.value  # type: ignore[return-value]
        reads = SourceReads(lambda sources: self._may_read(caller, sources))
        value = compute(reads)
        made = _Entry(value, frozenset(reads.used), frozenset(reads.withheld))
        with self._lock:
            self._counts["misses"] += 1
            if len(made.used) + len(made.withheld) <= self._max_sources:
                others = [
                    entry
                    for entry in self._entries.get(key, ())
                    if (entry.used, entry.withheld) != (made.used, made.withheld)
                ]
                self._entries[key] = (made, *others)[: self._variants]
                self._entries.move_to_end(key)
                if len(self._entries) > self._max_keys:
                    self._entries.popitem(last=False)
        return value

    def forget(self, key: Hashable) -> bool:
        """Drop all results of ``key``; returns whether there were any."""
        with self._lock:
            return self._entries.pop(key, None) is not None

    def stats(self) -> dict[str, int]:
        """Keys now, hits and misses, for the operator. Do not show them to callers."""
        with self._lock:
            return {"keys": len(self._entries), **self._counts}
