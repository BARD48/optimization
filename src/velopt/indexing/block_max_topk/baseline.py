"""The usual way: add up the score of every matching document, sort, keep the first k."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from velopt.indexing.block_max_topk.optimized import TopHits


class FullIndex:
    """An inverted index without bounds: every posting of every query term is read."""

    def __init__(self, documents: Iterable[Mapping[str, float]]) -> None:
        self._postings: dict[str, list[tuple[int, float]]] = {}
        for number, weights in enumerate(documents):
            for term, weight in weights.items():
                self._postings.setdefault(term, []).append((number, weight))

    def search(self, query: Mapping[str, float], k: int) -> TopHits:
        scores: dict[int, float] = {}
        for term, factor in query.items():
            for document, weight in self._postings.get(term, ()):
                scores[document] = scores.get(document, 0.0) + factor * weight
        ranked = sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))
        return TopHits(ranked[:k], len(scores))
