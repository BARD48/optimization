"""The usual way: one index for everything, a full ranking, and a filter behind it."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Collection, Iterable


class FilteredRanking:
    """Ranks all items that match and then drops those the caller may not see.

    The word statistics leave out restricted items. Counting them, as such an index often does,
    would let a caller notice hidden items by the scores of visible ones.
    """

    def __init__(self) -> None:
        self._items: dict[int, tuple[Counter[str], frozenset[str] | None]] = {}
        self._postings: dict[str, dict[int, int]] = {}
        self._common = 0
        self._common_holders: Counter[str] = Counter()

    def put(
        self, identity: int, words: Iterable[str], readers: Collection[str] | None = None
    ) -> None:
        self.remove(identity)
        counts = Counter(words)
        self._items[identity] = (counts, None if readers is None else frozenset(readers))
        for word, count in counts.items():
            self._postings.setdefault(word, {})[identity] = count
        if readers is None:
            self._common += 1
            self._common_holders.update(counts.keys())

    def remove(self, identity: int) -> bool:
        if identity not in self._items:
            return False
        counts, readers = self._items.pop(identity)
        for word in counts:
            del self._postings[word][identity]
        if readers is None:
            self._common -= 1
            self._common_holders.subtract(counts.keys())
        return True

    def ranking(self, words: Iterable[str]) -> list[tuple[int, float]]:
        """All matching items, best first, whoever may see them."""
        scores: dict[int, float] = {}
        for word in dict.fromkeys(words):
            weight = math.log(1 + (1 + self._common) / (1 + self._common_holders[word]))
            for identity, count in self._postings.get(word, {}).items():
                scores[identity] = scores.get(identity, 0.0) + weight * (count / (count + 1))
        return sorted(scores.items(), key=lambda hit: (-hit[1], hit[0]))

    def search(self, words: Iterable[str], k: int, caller: str) -> list[tuple[int, float]]:
        """The best ``k`` items among those that ``caller`` may see."""
        hits: list[tuple[int, float]] = []
        for hit in self.ranking(words):
            if len(hits) == k:
                break
            readers = self._items[hit[0]][1]
            if readers is None or caller in readers:
                hits.append(hit)
        return hits
