"""The usual way: a dictionary with a list for every key."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Hashable, Iterable, Iterator
from typing import Any


class DictOfLists:
    """The same interface on ``defaultdict(list)``."""

    def __init__(self, pairs: Iterable[tuple[Hashable, Any]] = ()) -> None:
        self._values: defaultdict[Hashable, list[Any]] = defaultdict(list)
        for key, value in pairs:
            self._values[key].append(value)

    def add(self, key: Hashable, value: Any) -> None:
        self._values[key].append(value)

    def get(self, key: Hashable) -> tuple[Any, ...]:
        return tuple(self._values.get(key, ()))

    def items(self) -> Iterator[tuple[Hashable, tuple[Any, ...]]]:
        return ((key, tuple(held)) for key, held in self._values.items())

    def __len__(self) -> int:
        return len(self._values)
