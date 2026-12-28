"""The usual way: the exact similarity of every pair, compared with the limit afterwards."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from difflib import SequenceMatcher

from velopt.indexing.bound_cascade.optimized import BestMatch, SimilarPairs


def best_match(query: str, candidates: Sequence[str], minimum: float = 0.0) -> BestMatch:
    """Compare every candidate and keep the best. Of equal scores the first wins."""
    matcher = SequenceMatcher(None, "", query, autojunk=False)
    best, score = None, 0.0
    for index, candidate in enumerate(candidates):
        matcher.set_seq1(candidate)
        value = matcher.ratio()
        if value >= minimum and (best is None or value > score):
            best, score = index, value
    return BestMatch(best, score, len(candidates))


def similar_pairs(items: Iterable[str], threshold: float) -> SimilarPairs:
    """Compare every pair and keep those that reach the threshold."""
    texts = list(items)
    matcher = SequenceMatcher(None, autojunk=False)
    pairs = []
    for i, first in enumerate(texts):
        matcher.set_seq2(first)
        for j in range(i + 1, len(texts)):
            matcher.set_seq1(texts[j])
            value = matcher.ratio()
            if value >= threshold:
                pairs.append((i, j, value))
    return SimilarPairs(pairs, len(texts) * (len(texts) - 1) // 2)
