"""The usual way: the new version starts with an empty cache and leaves the old entries behind."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Hashable
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)


class EmptyStart(Generic[K]):
    """A cache with a byte budget that knows nothing of the old layout."""

    def __init__(self, budget: int) -> None:
        self._budget = budget
        self._entries: OrderedDict[K, bytes] = OrderedDict()
        self.weight = 0

    def get(self, key: K) -> bytes | None:
        if key not in self._entries:
            return None
        self._entries.move_to_end(key)
        return self._entries[key]

    def set(self, key: K, entry: bytes) -> None:
        if key in self._entries:
            self.weight -= len(self._entries.pop(key))
        if len(entry) <= self._budget:
            self._entries[key] = entry
            self.weight += len(entry)
            while self.weight > self._budget:
                self.weight -= len(self._entries.popitem(last=False)[1])
