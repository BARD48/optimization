"""The usual way: every partition has the same kind of index, one sorted list."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Hashable
from typing import Any


class SortedIndex:
    """The same methods as the tiered index, without a lock."""

    def __init__(self) -> None:
        self._partitions: dict[Hashable, list[tuple[Any, Any]]] = {}

    def add(self, partition: Hashable, key: Any, identity: Any) -> bool:
        held = self._partitions.setdefault(partition, [])
        at = bisect_left(held, (key, identity))
        if at < len(held) and held[at] == (key, identity):
            return False
        held.insert(at, (key, identity))
        return True

    def remove(self, partition: Hashable, key: Any, identity: Any) -> bool:
        held = self._partitions.get(partition, [])
        at = bisect_left(held, (key, identity))
        if at == len(held) or held[at] != (key, identity):
            return False
        del held[at]
        if not held:
            del self._partitions[partition]
        return True

    def between(self, partition: Hashable, low: Any, high: Any) -> list[tuple[Any, Any]]:
        held = self._partitions.get(partition, [])
        return held[bisect_left(held, (low,)) : bisect_left(held, (high,))]
