"""The best k documents for a weighted query without scoring every document that matches.

Documents are numbered, and the numbers are cut into blocks. For every term the index knows the
largest weight in each block. The sum of these maxima is a bound that no document of the block can
exceed, so a block whose bound is below the k-th best score found so far is never opened.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from heapq import heappush, heapreplace


@dataclass(frozen=True, slots=True)
class TopHits:
    """``hits`` are (document, score), best first; equal scores are ordered by document number."""

    hits: list[tuple[int, float]]
    scored: int  #: how many documents were given a score to find them


@dataclass(slots=True)
class _Block:
    """The documents of one block that hold one term, with the term's weight in each."""

    highest: float
    documents: list[int]
    weights: list[float]


class BlockMaxIndex:
    """An index over documents given as ``{term: weight}``; the first document has number 0.

    Weights say how much a term counts in a document (BM25, tf-idf, a learned weight). They must be
    finite and not negative, because a negative weight would make the bounds wrong. The index does
    not change after it is built, so threads may share it.
    """

    def __init__(self, documents: Iterable[Mapping[str, float]], *, block_size: int = 32) -> None:
        if block_size < 1:
            raise ValueError("block_size must be at least 1")
        self._terms: dict[str, dict[int, _Block]] = {}
        for number, weights in enumerate(documents):
            for term, weight in weights.items():
                if not (0 <= weight < math.inf):
                    raise ValueError(f"document {number}: weight {weight} of {term!r}")
                blocks = self._terms.setdefault(term, {})
                block = blocks.get(number // block_size)
                if block is None:
                    blocks[number // block_size] = _Block(weight, [number], [weight])
                else:
                    block.highest = max(block.highest, weight)
                    block.documents.append(number)
                    block.weights.append(weight)

    def search(self, query: Mapping[str, float], k: int) -> TopHits:
        """The ``k`` documents with the highest sum of query weight times document weight.

        Only documents that hold at least one term of the query are found. Query weights must be
        finite and not negative.
        """
        if k < 0:
            raise ValueError("k must not be negative")
        for term, factor in query.items():
            if not (0 <= factor < math.inf):
                raise ValueError(f"query weight {factor} of {term!r}")
        if k == 0:
            return TopHits([], 0)
        terms = [
            (self._terms[term], factor) for term, factor in query.items() if term in self._terms
        ]
        # Bounds and scores are added up in the same order of terms. Rounding keeps "not larger"
        # at every step, so a bound is never below a score of its block, not even by one digit.
        bounds: dict[int, float] = {}
        for blocks, factor in terms:
            for number, block in blocks.items():
                bounds[number] = bounds.get(number, 0.0) + factor * block.highest

        best: list[tuple[float, int]] = []  # a heap of (score, -document); the worst is on top
        scored = 0
        for number in sorted(bounds, key=lambda number: -bounds[number]):
            # An equal bound may hide an equal score with a lower document number: look inside.
            if len(best) == k and bounds[number] < best[0][0]:
                break
            scores: dict[int, float] = {}
            for blocks, factor in terms:
                found = blocks.get(number)
                if found is not None:
                    for document, weight in zip(found.documents, found.weights, strict=True):
                        scores[document] = scores.get(document, 0.0) + factor * weight
            scored += len(scores)
            for document, score in scores.items():
                if len(best) < k:
                    heappush(best, (score, -document))
                elif (score, -document) > best[0]:
                    heapreplace(best, (score, -document))
        return TopHits([(-minus, score) for score, minus in sorted(best, reverse=True)], scored)
