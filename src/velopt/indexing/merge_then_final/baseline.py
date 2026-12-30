"""The usual way: a complete search for each part, and one more final stage for the merged list."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Sequence
from typing import TypeVar

from velopt.indexing.merge_then_final.optimized import CombinedHits

P = TypeVar("P")
C = TypeVar("C", bound=Hashable)


def search_each(
    parts: Iterable[P],
    gather: Callable[[P], Iterable[C]],
    final: Callable[[Sequence[C]], Sequence[float]],
    k: int,
) -> CombinedHits[C]:
    """Every part keeps its own best ``k``. What was found twice is scored twice, and once more."""
    scored = 0

    def best(candidates: list[C]) -> list[tuple[C, float]]:
        nonlocal scored
        if not candidates:
            return []
        scored += len(candidates)
        hits = zip(candidates, final(candidates), strict=True)
        return sorted(hits, key=lambda hit: -hit[1])[:k]

    merged: dict[C, None] = {}
    for part in parts:
        merged.update(dict.fromkeys(candidate for candidate, _ in best(list(gather(part)))))
    return CombinedHits(best(list(merged)), scored, 0)
