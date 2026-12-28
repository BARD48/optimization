"""The usual way: count every item exactly."""

from __future__ import annotations

from collections.abc import Callable

from velopt.serialization.cheap_unit_bound.optimized import BoundVerdict


class ExactLimit:
    def __init__(self, limit: int, count: Callable[[str], int]) -> None:
        self.limit, self._count = limit, count

    def check(self, text: str, kind: str) -> BoundVerdict:
        counted = self._count(text)
        return BoundVerdict(counted <= self.limit, len(text.encode()), counted)
