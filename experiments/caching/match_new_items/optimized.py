"""Find the cached rankings that a new item could enter, and leave the others alone.

No dependency names the new item, because nothing has read it so far. But a ranking knows the score
of its last place, and the new item can be scored against the query. If it does not reach the last
place, the ranking is what it was. **That holds only if a score depends on nothing but the query and
the item itself.**
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable, Sequence
from typing import Generic, NamedTuple, TypeVar

Q = TypeVar("Q", bound=Hashable)
T = TypeVar("T")

Hit = tuple[int, float]  #: identity and score


class _Ranking(NamedTuple):
    hits: tuple[Hit, ...]
    members: frozenset[int]


class RankingCache(Generic[Q, T]):
    """The best ``k`` items for up to ``max_queries`` queries.

    ``score(query, item)`` returns the score, or ``None`` if the item does not match at all. It
    must give the scores of the rankings, and must not look at anything but its two arguments.
    Rankings are ordered by falling score and, among equal scores, by rising identity. Report every
    new and every removed item, after the change is visible to the search; a changed item is
    removed and added. Thread-safe; searches run outside the lock.
    """

    def __init__(
        self, score: Callable[[Q, T], float | None], k: int, *, max_queries: int = 1000
    ) -> None:
        if k < 1 or max_queries < 1:
            raise ValueError("k and max_queries must be at least 1")
        self._score = score
        self._k = k
        self._max_queries = max_queries
        self._lock = threading.RLock()
        self._rankings: OrderedDict[Q, _Ranking] = OrderedDict()
        self._changes = 0

    def get(self, query: Q, search: Callable[[Q], Sequence[Hit]]) -> list[Hit]:
        """The stored ranking, or the result of ``search(query)``, which must be the best ``k``.

        If items were added or removed during the search, its result is returned and not stored.
        """
        with self._lock:
            held = self._rankings.get(query)
            if held is not None:
                self._rankings.move_to_end(query)
                return list(held.hits)
            began = self._changes
        hits = tuple(search(query))
        with self._lock:
            if self._changes == began:
                self._rankings[query] = _Ranking(hits, frozenset(number for number, _ in hits))
                self._rankings.move_to_end(query)
                if len(self._rankings) > self._max_queries:
                    self._rankings.popitem(last=False)
        return list(hits)

    def added(self, identity: int, item: T) -> list[Q]:
        """Drop the rankings that ``item`` can enter, and return their queries."""
        with self._lock:
            self._changes += 1
            concerned = [
                query
                for query, ranking in self._rankings.items()
                if self._enters(ranking, identity, self._score(query, item))
            ]
            for query in concerned:
                del self._rankings[query]
            return concerned

    def removed(self, identity: int) -> list[Q]:
        """Drop the rankings that contain the item, and return their queries."""
        with self._lock:
            self._changes += 1
            concerned = [q for q, ranking in self._rankings.items() if identity in ranking.members]
            for query in concerned:
                del self._rankings[query]
            return concerned

    def __len__(self) -> int:
        return len(self._rankings)

    def _enters(self, ranking: _Ranking, identity: int, score: float | None) -> bool:
        if score is None:
            return False
        if len(ranking.hits) < self._k:
            return True
        last, least = ranking.hits[-1]
        return not score < least and (score != least or identity < last)
