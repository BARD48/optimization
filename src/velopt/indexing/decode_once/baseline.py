"""The usual way: a helper that reads one weight from a packed record, called for every term."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Mapping
from typing import TypeVar

Identity = TypeVar("Identity", bound=Hashable)
Packed = TypeVar("Packed")


def weight_of(
    packed: Packed, term: str, decode: Callable[[Packed], Mapping[str, float]]
) -> float | None:
    """One weight of a record. Looks harmless, and unpacks the whole record."""
    return decode(packed).get(term)


def score_each_term(
    query: Mapping[str, float],
    candidates: Iterable[tuple[Identity, Packed]],
    decode: Callable[[Packed], Mapping[str, float]],
) -> list[tuple[Identity, float]]:
    """The score of every candidate, in the order of ``candidates``."""
    scores = []
    for identity, packed in candidates:
        score = 0.0
        for term, factor in query.items():
            weight = weight_of(packed, term, decode)
            if weight is not None:
                score += factor * weight
        scores.append((identity, score))
    return scores
