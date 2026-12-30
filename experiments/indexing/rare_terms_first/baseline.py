"""The usual way: every document with any of the query's terms is a candidate."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from experiments.indexing.rare_terms_first.optimized import TieredHits


class FullIndex:
    """Scores all matching documents. Always finds the best ones."""

    def __init__(self, documents: Iterable[Mapping[str, float]]) -> None:
        self._postings: dict[str, list[tuple[int, float]]] = {}
        for number, weights in enumerate(documents):
            for term, weight in weights.items():
                self._postings.setdefault(term, []).append((number, weight))

    def scores(self, query: Mapping[str, float]) -> dict[int, float]:
        """The score of every matching document."""
        scores: dict[int, float] = {}
        for term, factor in query.items():
            for document, weight in self._postings.get(term, ()):
                scores[document] = scores.get(document, 0.0) + factor * weight
        return scores

    def search(self, query: Mapping[str, float], k: int) -> TieredHits:
        scores = self.scores(query)
        ranked = sorted(scores.items(), key=lambda hit: (-hit[1], hit[0]))
        return TieredHits(ranked[:k], len(scores), True)
