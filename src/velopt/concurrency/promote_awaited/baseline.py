"""The usual way: one order for all, and a key that is there already is ignored."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Hashable
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class UniqueQueue(Generic[K, V]):
    """First in, first out, unique by key. Whether somebody waits for an entry changes nothing."""

    def __init__(self) -> None:
        self._entries: OrderedDict[K, V] = OrderedDict()
        self._running: set[K] = set()

    def __len__(self) -> int:
        return len(self._entries)

    def add(self, key: K, item: V, *, awaited: bool = False) -> str:
        if key in self._running:
            return "running"
        if key in self._entries:
            return "waiting"
        self._entries[key] = item
        return "added"

    def pop(self) -> tuple[K, V]:
        key, item = self._entries.popitem(last=False)
        self._running.add(key)
        return key, item

    def done(self, key: K) -> None:
        self._running.remove(key)
