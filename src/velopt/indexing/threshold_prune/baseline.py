"""The usual way: compute every part of every score, then compare with the threshold."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import TypeVar

from velopt.indexing.threshold_prune.optimized import Scored, ScorePart

T = TypeVar("T")


def score_above(
    items: Iterable[T], parts: Sequence[ScorePart[T]], threshold: float
) -> list[Scored[T]]:
    """The items whose parts add up to at least ``threshold``, in their original order."""
    found = []
    for item in items:
        score = 0.0
        for part in parts:
            score += part.compute(item)
        if score >= threshold:
            found.append(Scored(item, score))
    return found
