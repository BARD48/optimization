"""The usual way: every pass scores its whole pool."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Sequence
from typing import TypeVar

T = TypeVar("T")


def rank_all(
    score_many: Callable[[Sequence[T]], Sequence[float]],
    pool: Iterable[T],
    *,
    identity: Callable[[T], Hashable] = lambda item: item,  # type: ignore[assignment, return-value]
) -> list[tuple[T, float]]:
    """The items of ``pool`` with their scores, best first; ties stay in the pool's order."""
    items: dict[Hashable, T] = {}
    for item in pool:
        items.setdefault(identity(item), item)
    different = list(items.values())
    scores = score_many(different) if different else []
    return sorted(zip(different, scores, strict=True), key=lambda pair: pair[1], reverse=True)
