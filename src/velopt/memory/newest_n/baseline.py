"""The usual way: append everything, and cut out the newest when somebody asks."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Hashable
from operator import itemgetter
from typing import Any


class KeepAll:
    """The same questions, answered from the complete history."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._items: defaultdict[Hashable, list[tuple[Any, Any]]] = defaultdict(list)

    def add(self, key: Hashable, item: Any, at: Any = 0) -> None:
        self._items[key].append((at, item))

    def newest(self, key: Hashable) -> list[Any]:
        ordered = sorted(self._items.get(key, ()), key=itemgetter(0))
        return [item for _, item in reversed(ordered[-self._limit :])]

    def keys(self) -> list[Hashable]:
        return list(self._items)

    def __len__(self) -> int:
        return sum(map(len, self._items.values()))
