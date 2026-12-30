"""The usual way: the caller is a part of the key, so nobody shares anything."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Collection, Hashable
from typing import Any, Generic, TypeVar

from velopt.caching.source_checked_hits.optimized import SourceReads

Caller = TypeVar("Caller", bound=Hashable)
V = TypeVar("V")


class PerCallerCache(Generic[Caller, V]):
    """The same interface. A right that is taken away goes on to work until the entry is gone."""

    def __init__(
        self,
        may_read: Callable[[Caller, Collection[Hashable]], Collection[Hashable]],
        *,
        max_keys: int = 10_000,
    ) -> None:
        self._may_read = may_read
        self._max_keys = max_keys
        self._lock = threading.RLock()
        self._entries: OrderedDict[tuple[Caller, Hashable], V] = OrderedDict()
        self._counts = {"hits": 0, "misses": 0}

    def get(self, key: Hashable, caller: Caller, compute: Callable[[SourceReads], V]) -> V | Any:
        place = (caller, key)
        with self._lock:
            if place in self._entries:
                self._counts["hits"] += 1
                self._entries.move_to_end(place)
                return self._entries[place]
        value = compute(SourceReads(lambda sources: self._may_read(caller, sources)))
        with self._lock:
            self._counts["misses"] += 1
            self._entries[place] = value
            if len(self._entries) > self._max_keys:
                self._entries.popitem(last=False)
        return value

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"keys": len(self._entries), **self._counts}
