"""The usual way: every hit compares the versions of everything the entry was made from."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Any, Generic, TypeVar

from velopt.caching.reverse_dependencies.optimized import SourceLog

V = TypeVar("V")


class _VersionLog(SourceLog):
    """Notes the version of each source when it is reported, which is before it is read."""

    def __init__(self, versions: dict[Hashable, int]) -> None:
        super().__init__()
        self._versions = versions
        self.seen: dict[Hashable, int] = {}

    def on(self, source: Hashable) -> None:
        super().on(source)
        self.seen.setdefault(source, self._versions.get(source, 0))


class CheckedCache(Generic[V]):
    """The same interface. A change only raises a number; the work is done at the hits."""

    def __init__(self, *, max_entries: int = 10_000) -> None:
        self._max_entries = max_entries
        self._versions: dict[Hashable, int] = {}
        self._entries: OrderedDict[Hashable, tuple[V, dict[Hashable, int]]] = OrderedDict()
        self.checks = 0  #: versions compared

    def get(self, key: Hashable, compute: Callable[[SourceLog], V]) -> V | Any:
        entry = self._entries.get(key)
        if entry is not None:
            value, versions = entry
            self.checks += len(versions)
            if all(self._versions.get(source, 0) == known for source, known in versions.items()):
                self._entries.move_to_end(key)
                return value
        log = _VersionLog(self._versions)
        value = compute(log)
        self._entries[key] = (value, log.seen)
        self._entries.move_to_end(key)
        if len(self._entries) > self._max_entries:
            self._entries.popitem(last=False)
        return value

    def changed(self, source: Hashable) -> int:
        self._versions[source] = self._versions.get(source, 0) + 1
        return 0
