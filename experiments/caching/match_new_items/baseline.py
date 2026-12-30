"""The usual way: any change of the collection drops all rankings."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Hashable, Sequence
from typing import Generic, TypeVar

Q = TypeVar("Q", bound=Hashable)
T = TypeVar("T")

Hit = tuple[int, float]


class DropAll(Generic[Q, T]):
    """The same interface. Right for every kind of score."""

    def __init__(
        self, score: Callable[[Q, T], float | None], k: int, *, max_queries: int = 1000
    ) -> None:
        self._max_queries = max_queries
        self._rankings: OrderedDict[Q, list[Hit]] = OrderedDict()

    def get(self, query: Q, search: Callable[[Q], Sequence[Hit]]) -> list[Hit]:
        if query not in self._rankings:
            self._rankings[query] = list(search(query))
            if len(self._rankings) > self._max_queries:
                self._rankings.popitem(last=False)
        self._rankings.move_to_end(query)
        return list(self._rankings[query])

    def added(self, identity: int, item: T) -> list[Q]:
        dropped = list(self._rankings)
        self._rankings.clear()
        return dropped

    def removed(self, identity: int) -> list[Q]:
        return self.added(identity, None)  # type: ignore[arg-type]
