"""The usual way: compare a new item with every item that is already there."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Generic, TypeVar

T = TypeVar("T")
Pair = tuple[Hashable, Hashable]


class AllPairs(Generic[T]):
    """The matching pairs among a changing set of items, found by comparing with all of them."""

    def __init__(self, matches: Callable[[T, T], object]) -> None:
        self._matches = matches
        self._items: dict[Hashable, T] = {}
        self._pairs: set[Pair] = set()
        self.compared = 0

    def pairs(self) -> set[Pair]:
        return set(self._pairs)

    def put(self, identity: Hashable, item: T) -> None:
        if identity in self._items:
            self._pairs = {pair for pair in self._pairs if identity not in pair}
        self._items[identity] = item  # a replaced item keeps its place in the order
        passed = False
        for other, known in self._items.items():
            if other == identity:
                passed = True
                continue
            self.compared += 1
            if self._matches(item, known):
                self._pairs.add((identity, other) if passed else (other, identity))

    def remove(self, identity: Hashable) -> None:
        del self._items[identity]
        self._pairs = {pair for pair in self._pairs if identity not in pair}
