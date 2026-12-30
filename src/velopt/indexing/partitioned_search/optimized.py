"""Ranked search where some items are visible only to some callers.

Items that everybody may see are searched through an inverted index. The few restricted items are
compared one by one, and only those the caller may see. Both parts use the same scores, so their
results can be merged by one order. Word statistics come from the common items alone: a hidden item
cannot change a score, and so cannot betray itself.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from heapq import nsmallest


@dataclass(frozen=True, slots=True)
class PartitionedHits:
    """``hits`` are (identity, score), best first; equal scores are ordered by identity."""

    hits: list[tuple[int, float]]
    compared: int  #: how many restricted items were scored for this caller


@dataclass(frozen=True, slots=True)
class _Restricted:
    counts: Counter[str]
    readers: frozenset[str]


class PartitionedIndex:
    """Items made of words, each visible to everybody or to a set of named readers.

    The score of an item is the sum over the different query words of how often the item has the
    word, dampened, times how rare the word is among the common items. An item without any query
    word is not a hit. Not safe for concurrent use without a lock.
    """

    def __init__(self) -> None:
        self._common: dict[int, Counter[str]] = {}
        self._postings: dict[str, dict[int, int]] = {}
        self._restricted: dict[int, _Restricted] = {}

    def __len__(self) -> int:
        return len(self._common) + len(self._restricted)

    def put(
        self, identity: int, words: Iterable[str], readers: Collection[str] | None = None
    ) -> None:
        """Add or replace an item. ``readers=None`` makes it visible to everybody.

        A change of ``readers`` moves the item between the two parts. An empty collection of
        readers hides it from everybody.
        """
        if isinstance(readers, str):
            raise TypeError("readers must be a collection of names, not one string")
        counts = Counter(words)
        allowed = None if readers is None else frozenset(readers)
        self.remove(identity)
        if allowed is not None:
            self._restricted[identity] = _Restricted(counts, allowed)
            return
        self._common[identity] = counts
        for word, count in counts.items():
            self._postings.setdefault(word, {})[identity] = count

    def remove(self, identity: int) -> bool:
        """Take an item out; returns whether it was there."""
        if self._restricted.pop(identity, None) is not None:
            return True
        counts = self._common.pop(identity, None)
        if counts is None:
            return False
        for word in counts:
            holders = self._postings[word]
            del holders[identity]
            if not holders:
                del self._postings[word]
        return True

    def search(self, words: Iterable[str], k: int, caller: str) -> PartitionedHits:
        """The best ``k`` items among those that ``caller`` may see."""
        if k < 0:
            raise ValueError("k must not be negative")
        query = []
        for word in dict.fromkeys(words):
            holders = self._postings.get(word, {})
            query.append((word, holders, self._rarity(len(holders))))

        # Both parts add the words in the same order, so equal items get equal floats.
        scores: dict[int, float] = {}
        for _, holders, weight in query:
            for identity, count in holders.items():
                scores[identity] = scores.get(identity, 0.0) + weight * (count / (count + 1))
        compared = 0
        for identity, item in self._restricted.items():
            if caller not in item.readers:
                continue
            compared += 1
            score, found = 0.0, False
            for word, _, weight in query:
                count = item.counts.get(word, 0)
                if count:
                    score, found = score + weight * (count / (count + 1)), True
            if found:
                scores[identity] = score
        best = nsmallest(k, scores.items(), key=lambda hit: (-hit[1], hit[0]))
        return PartitionedHits(best, compared)

    def _rarity(self, holders: int) -> float:
        return math.log(1 + (1 + len(self._common)) / (1 + holders))
