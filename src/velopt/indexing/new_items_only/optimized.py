"""Rank a growing pool of candidates and score each of them only once."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Sequence
from typing import Generic, TypeVar

T = TypeVar("T")


def _itself(item: object) -> Hashable:
    return item  # type: ignore[return-value]


class Rescorer(Generic[T]):
    """Ranks pools of candidates for one query, and remembers the scores between passes.

    ``score_many(items)`` returns one number per item, in the same order. The number must depend
    on the item (and the query) alone and not on the other items of the call; otherwise scores of
    different passes cannot be compared. ``identity`` names an item, by default the item itself.

    Make one object per query. Not safe for concurrent use without a lock.
    """

    def __init__(
        self,
        score_many: Callable[[Sequence[T]], Sequence[float]],
        *,
        identity: Callable[[T], Hashable] = _itself,
    ) -> None:
        self._score_many = score_many
        self._identity = identity
        self._scores: dict[Hashable, float] = {}
        self.calls = 0  #: how often ``score_many`` returned scores

    @property
    def scored(self) -> int:
        """How many different items have a score."""
        return len(self._scores)

    def rank(self, pool: Iterable[T]) -> list[tuple[T, float]]:
        """The items of ``pool`` with their scores, best first; ties stay in the pool's order.

        An item that occurs more than once in the pool is listed once. Only items without a score
        are passed to ``score_many``, in one call, or in none if there are no such items. If that
        call raises, or returns a wrong number of scores or a NaN (``ValueError``), nothing of it
        is remembered.
        """
        items: dict[Hashable, T] = {}
        for item in pool:
            items.setdefault(self._identity(item), item)
        new = [name for name in items if name not in self._scores]
        if new:
            scores = list(self._score_many([items[name] for name in new]))
            if len(scores) != len(new):
                raise ValueError(f"{len(new)} items were given to be scored, got {len(scores)}")
            if any(score != score for score in scores):
                raise ValueError("a score is not a number (NaN)")
            self._scores.update(zip(new, scores, strict=True))
            self.calls += 1
        ranked = [(item, self._scores[name]) for name, item in items.items()]
        ranked.sort(key=lambda pair: pair[1], reverse=True)
        return ranked
