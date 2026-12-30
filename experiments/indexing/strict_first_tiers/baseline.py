"""The usual way: every permitted document with any of the query's terms is scored."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping

from experiments.indexing.strict_first_tiers.optimized import TierHits


class ExhaustiveIndex:
    """Scores all matching documents. Always finds the best ones."""

    def __init__(self, documents: Iterable[Mapping[str, float]]) -> None:
        self._postings: dict[str, list[tuple[int, float]]] = {}
        for number, weights in enumerate(documents):
            for term, weight in weights.items():
                self._postings.setdefault(term, []).append((number, weight))

    def scores(
        self, query: Mapping[str, float], allowed: Callable[[int], object] | None = None
    ) -> dict[int, float]:
        """The score of every matching document that the caller may see."""
        scores: dict[int, float] = {}
        for term, factor in query.items():
            for document, weight in self._postings.get(term, ()):
                scores[document] = scores.get(document, 0.0) + factor * weight
        if allowed is not None:
            scores = {document: score for document, score in scores.items() if allowed(document)}
        return scores

    def search(
        self,
        query: Mapping[str, float],
        k: int,
        *,
        allowed: Callable[[int], object] | None = None,
    ) -> TierHits:
        scores = self.scores(query, allowed)
        ranked = sorted(scores.items(), key=lambda hit: (-hit[1], hit[0]))
        read = sum(len(self._postings.get(term, ())) for term in query)
        return TierHits(ranked[:k], len(scores), read, True)
