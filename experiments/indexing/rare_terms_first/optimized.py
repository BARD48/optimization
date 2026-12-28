"""EXPERIMENT: ranked search that takes its candidates from the rarest query terms only.

Common terms have the longest lists and the smallest weights, so it is tempting to leave them out
when candidates are collected. This is quick, and it can lose results: a document that holds only
the common terms of a query is never looked at, however high its score would be.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from heapq import nsmallest


@dataclass(frozen=True, slots=True)
class TieredHits:
    """``hits`` are (document, score), best first; equal scores are ordered by document number."""

    hits: list[tuple[int, float]]
    scored: int  #: how many documents were given a score
    complete: bool  #: every query term gave candidates, so nothing can be missing


class RareFirstIndex:
    """An index over documents given as ``{term: weight}``; the first document has number 0.

    Does not change after it is built; threads may share it.
    """

    def __init__(self, documents: Iterable[Mapping[str, float]]) -> None:
        self._weights: dict[str, dict[int, float]] = {}
        for number, weights in enumerate(documents):
            for term, weight in weights.items():
                self._weights.setdefault(term, {})[number] = weight

    def search(self, query: Mapping[str, float], k: int, *, enough: int) -> TieredHits:
        """The best ``k`` of the candidates, which are not always the best ``k`` of all documents.

        Terms are taken from the rarest to the most common, and their documents become candidates,
        until there are at least ``enough`` of them. The candidates' scores count all terms of the
        query and are exact. If ``complete`` is false, better documents may be missing.
        """
        if k < 0 or enough < k:
            raise ValueError("k must not be negative, and enough must be at least k")
        terms = [
            (self._weights[term], factor) for term, factor in query.items() if term in self._weights
        ]
        candidates: set[int] = set()
        used = 0
        for weights, _ in sorted(terms, key=lambda pair: len(pair[0])):
            if len(candidates) >= enough:
                break
            candidates.update(weights)
            used += 1
        scores = []
        for document in candidates:
            score = 0.0
            for weights, factor in terms:
                weight = weights.get(document)
                if weight is not None:
                    score += factor * weight
            scores.append((document, score))
        best = nsmallest(k, scores, key=lambda hit: (-hit[1], hit[0]))
        return TieredHits(best, len(candidates), used == len(terms))
