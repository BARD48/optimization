"""One query against many texts: everything that depends on one side is worked out once.

A match score looks at the folded words of both sides. Folding, splitting, sorting the query into
words and numbers and building its pattern give the same answer for every candidate, so they are
done when the query is prepared; the same goes for a text that meets several queries.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

_WORD = re.compile(r"\w+")


@dataclass(frozen=True, slots=True)
class MatchScore:
    """How a text answers a query. ``total`` is computed from the other fields."""

    near: bool  #: all words of the query, in order, at most two other words between neighbours
    words: int  #: different query words that are words of the text
    beginnings: int  #: different query words that only begin a word of the text
    numbers: int  #: different query numbers that occur in the text
    total: float


@dataclass(frozen=True, slots=True)
class ItemFeatures:
    """What a score needs to know about a text. Independent of the query, so it can be kept."""

    joined: str  #: the folded words with a space before, between and after them
    words: frozenset[str]


def _fold(text: str) -> list[str]:
    return _WORD.findall(unicodedata.normalize("NFKC", text).casefold())


def prepare_item(text: str) -> ItemFeatures:
    """Fold and split a text once. Keep the result if the text will meet another query."""
    words = _fold(text)
    return ItemFeatures(f" {' '.join(words)} ", frozenset(words))


class Prepared:
    """A query, ready to be compared with any number of texts. Immutable; threads may share it."""

    __slots__ = ("_near", "_numbers", "_size", "_words")

    def __init__(self, query: str) -> None:
        ordered = _fold(query)
        different = dict.fromkeys(ordered)
        self._numbers = frozenset(word for word in different if word.isdecimal())
        self._words = tuple(word for word in different if word not in self._numbers)
        self._size = len(different)
        gap = r" (?:\S+ ){0,2}"
        self._near = re.compile(f" {gap.join(map(re.escape, ordered))} ") if ordered else None

    def score(self, item: ItemFeatures) -> MatchScore:
        if self._near is None:
            return MatchScore(False, 0, 0, 0, 0.0)
        joined = item.joined
        words = beginnings = 0
        for word in self._words:
            if word in item.words:
                words += 1
            elif f" {word}" in joined:
                beginnings += 1
        numbers = len(self._numbers & item.words)
        # The pattern needs every word, so it is tried only where all of them are present.
        near = words + numbers == self._size and self._near.search(joined) is not None
        total = 4.0 * near + (2.0 * words + beginnings + 3.0 * numbers) / self._size
        return MatchScore(near, words, beginnings, numbers, total)


def score_all(query: str | Prepared, items: Iterable[str | ItemFeatures]) -> list[MatchScore]:
    """The score of every item, in the order of ``items``.

    Items may be plain texts or the results of :func:`prepare_item`, also mixed.
    """
    prepared = Prepared(query) if isinstance(query, str) else query
    return [prepared.score(prepare_item(item) if isinstance(item, str) else item) for item in items]
