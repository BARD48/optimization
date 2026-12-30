"""The usual way: the whole joined result is cached for a while."""

from __future__ import annotations

import time
from collections.abc import Callable, Hashable
from typing import Any


class WholeResultCache:
    def __init__(
        self,
        decide: Callable[[Any], Any],
        fresh: Callable[[Any], Any],
        join: Callable[[Any, Any], Any],
        *,
        ttl: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._decide, self._fresh, self._join = decide, fresh, join
        self._ttl = ttl
        self._clock = clock
        self._entries: dict[tuple[Hashable, Hashable], tuple[float, Any]] = {}

    def get(self, key: Hashable, query: Hashable) -> Any:
        entry = self._entries.get((key, query))
        if entry is None or entry[0] <= self._clock():
            value = self._join(self._decide(key), self._fresh(query))
            entry = self._entries[key, query] = (self._clock() + self._ttl, value)
        return entry[1]
