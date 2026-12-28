"""The usual way: a sorted list of tuples, searched with ``bisect``."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Iterable

Pair = tuple[int, int]


class TuplePostings(list[Pair]):
    """A list that offers the same lookup."""

    def __init__(self, pairs: Iterable[Pair]) -> None:
        super().__init__(sorted(pairs))

    def fields(self, key: int) -> list[int]:
        start = bisect_left(self, (key,))
        end = bisect_left(self, (key + 1,), start)
        return [field for _, field in self[start:end]]
