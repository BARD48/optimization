"""The usual way: a complete search for each wording, merged afterwards."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Sequence
from typing import TypeVar

C = TypeVar("C", bound=Hashable)


def ranked(lists: Iterable[Iterable[C]], limit: int, constant: int = 60) -> list[C]:
    """Reciprocal rank fusion of several lists."""
    scores: dict[C, float] = {}
    for found in lists:
        for rank, candidate in enumerate(dict.fromkeys(found), 1):
            scores[candidate] = scores.get(candidate, 0.0) + 1 / (constant + rank)
    return sorted(scores, key=scores.__getitem__, reverse=True)[:limit]


def search_twice(
    wording: str,
    sources: Sequence[Callable[[str], Iterable[C]]],
    score: Callable[[Sequence[C]], Sequence[float]],
    *,
    other: str,
    limit: int = 30,
) -> list[tuple[C, float]]:
    """All sources and the scoring for ``wording``, all again for ``other``, best score first."""
    merged: dict[C, float] = {}
    for text in (wording, other):
        candidates = ranked([source(text) for source in sources], limit)
        for candidate, value in zip(candidates, score(candidates), strict=True):
            merged[candidate] = max(value, merged.get(candidate, value))
    return sorted(merged.items(), key=lambda hit: -hit[1])
