"""EXPERIMENT: ranked search that collects candidates from the strictest match to the loosest.

A search that accepts any word of the query matches a large part of a collection. Scoring all of it
is slow, and stopping after the first so many in storage order keeps arbitrary ones. Here the
documents with all informative words come first. While there is room, the demand is relaxed: all
words but one, smaller combinations, at last any word. Only the candidates are ranked.

It can lose results: one rare word can weigh more than two common ones together, and a document
that holds only the rare one is collected late or not at all.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from heapq import nsmallest
from itertools import combinations
from math import comb


@dataclass(frozen=True, slots=True)
class TierHits:
    """``hits`` are (document, score), best first; equal scores are ordered by document number."""

    hits: list[tuple[int, float]]
    scored: int  #: candidates, each given a score
    read: int  #: postings looked at while the candidates were collected
    complete: bool  #: every permitted document with a query word was a candidate


class StrictFirstIndex:
    """An index over documents given as ``{term: weight}``; the first document has number 0.

    The postings of each term are kept with the highest weight first. So when a tier is larger than
    the room that is left, the documents in which its rarest word counts most are taken.

    Does not change after it is built; threads may share it.
    """

    def __init__(self, documents: Iterable[Mapping[str, float]]) -> None:
        self._weights: dict[str, dict[int, float]] = {}
        count = 0
        for number, weights in enumerate(documents):
            count = number + 1
            for term, weight in weights.items():
                self._weights.setdefault(term, {})[number] = weight
        self._count = count
        self._ordered = {
            term: sorted(held, key=lambda number: (-held[number], number))
            for term, held in self._weights.items()
        }

    def search(
        self,
        query: Mapping[str, float],
        k: int,
        *,
        budget: int,
        allowed: Callable[[int], object] | None = None,
        common_share: float = 0.2,
        max_informative: int = 8,
        max_combinations: int = 32,
    ) -> TierHits:
        """The best ``k`` of at most ``budget`` candidates, ranked with all words of the query.

        A word is *informative* if at most ``common_share`` of the documents hold it; at most
        ``max_informative`` of the rarest ones count. If no word is, all known words are used.
        For ``m`` from all informative words down to one, the documents that hold ``m`` of them
        are collected, rarest combinations first. A level is skipped, and the ones below it, when
        it would take the number of combinations above ``max_combinations``. Last come the
        documents with any word of the query. Words that no document holds are ignored.

        ``allowed`` says which documents the caller may see. It is asked inside every tier, so
        others take no room, and at most once for each document. ``ValueError`` if ``k`` is
        negative, ``budget`` is below ``k`` or another limit is impossible.
        """
        if k < 0 or budget < k:
            raise ValueError("k must not be negative, and budget must be at least k")
        if not 0 < common_share <= 1 or max_informative < 1 or max_combinations < 0:
            raise ValueError("common_share, max_informative or max_combinations is impossible")
        terms = [term for term in query if term in self._weights]
        rarest = sorted(terms, key=lambda term: len(self._weights[term]))
        rare = [t for t in rarest if len(self._weights[t]) <= common_share * self._count]
        informative = (rare or rarest)[:max_informative]

        candidates: list[int] = []
        seen: set[int] = set()  # candidates and refused documents
        read = 0
        cut = False

        def take(driver: str, others: tuple[str, ...]) -> None:
            nonlocal read, cut
            holders = [self._weights[term] for term in others]
            for number in self._ordered[driver]:
                if len(candidates) >= budget:
                    cut = True
                    return
                read += 1
                if number in seen or not all(number in held for held in holders):
                    continue
                seen.add(number)
                if allowed is None or allowed(number):
                    candidates.append(number)

        used = 0
        for size in range(len(informative), 0, -1):
            used += comb(len(informative), size)
            if used > max_combinations or len(candidates) >= budget:
                break
            # ``informative`` is ordered by rarity, so the first word of a combination drives it.
            for chosen in combinations(informative, size):
                take(chosen[0], chosen[1:])
        cut = False  # only the last tier can say that nothing is left
        for term in rarest:
            take(term, ())

        factors = [(self._weights[term], query[term]) for term in terms]
        scores = []
        for number in candidates:
            score = 0.0
            for held, factor in factors:
                weight = held.get(number)
                if weight is not None:
                    score += factor * weight
            scores.append((number, score))
        best = nsmallest(k, scores, key=lambda hit: (-hit[1], hit[0]))
        return TierHits(best, len(candidates), read, not cut)
