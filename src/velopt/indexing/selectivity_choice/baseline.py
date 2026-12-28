"""The usual ways: always through the index, or always by reading the items in order."""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from heapq import nlargest


class ProbedLookup:
    """Newest items with a term, always found through an index of holders."""

    def __init__(self, items: Iterable[tuple[Hashable, Iterable[str]]]) -> None:
        self._stamps: dict[Hashable, int] = {}
        self._holders: dict[str, set[Hashable]] = {}
        for stamp, (identity, terms) in enumerate(items):
            self._stamps[identity] = stamp
            for term in terms:
                self._holders.setdefault(term, set()).add(identity)

    def newest(self, term: str, limit: int) -> list[Hashable]:
        return nlargest(limit, self._holders.get(term, ()), key=self._stamps.__getitem__)


class ScannedLookup:
    """Newest items with a term, always found by walking back from the newest item."""

    def __init__(self, items: Iterable[tuple[Hashable, Iterable[str]]]) -> None:
        self._terms = {identity: frozenset(terms) for identity, terms in items}

    def newest(self, term: str, limit: int) -> list[Hashable]:
        found: list[Hashable] = []
        for identity, terms in reversed(self._terms.items()):
            if len(found) == limit:
                break
            if term in terms:
                found.append(identity)
        return found
