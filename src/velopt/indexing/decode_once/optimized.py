"""Score compressed records against several terms, unpacking each record once."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Mapping
from typing import TypeVar

Identity = TypeVar("Identity", bound=Hashable)
Packed = TypeVar("Packed")


def score_decoded(
    query: Mapping[str, float],
    candidates: Iterable[tuple[Identity, Packed]],
    decode: Callable[[Packed], Mapping[str, float]],
) -> list[tuple[Identity, float]]:
    """The score of every candidate, in the order of ``candidates``.

    ``decode`` turns a packed record into its weights by term. The score is the sum over the
    query's terms of query weight times record weight; a term the record lacks adds nothing.
    ``decode`` is called once per candidate, or not at all if the query is empty, and only one
    decoded record is alive at a time. What ``decode`` raises is passed on.
    """
    terms = list(query.items())
    scores = []
    for identity, packed in candidates:
        score = 0.0
        if terms:
            weights = decode(packed)
            for term, factor in terms:
                weight = weights.get(term)
                if weight is not None:
                    score += factor * weight
        scores.append((identity, score))
    return scores
