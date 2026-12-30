"""The most similar strings, with the costly comparison only where cheap bounds allow a success.

The similarity is ``difflib``'s ratio: twice the number of matching characters, divided by the
length of both strings. Matching characters can never be more than the shorter string has, nor more
than the two strings have in common when order is ignored. Both limits cost next to nothing.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

#: A string as the set of its characters, each numbered by its occurrence: "aba" -> a0, b0, a1.
#: The common part of two such sets is the common part of the characters, repetitions included.
Characters = frozenset[tuple[str, int]]


@dataclass(frozen=True, slots=True)
class BestMatch:
    """``index`` is ``None`` if no candidate reached the minimum; ``score`` is then 0."""

    index: int | None
    score: float
    exact: int  #: how many candidates were compared exactly


@dataclass(frozen=True, slots=True)
class SimilarPairs:
    """``pairs`` are (i, j, score) with i < j, in ascending order."""

    pairs: list[tuple[int, int, float]]
    exact: int  #: how many pairs were compared exactly


def characters(text: str) -> Characters:
    """Prepare ``text`` for :func:`character_bound`."""
    seen: Counter[str] = Counter()
    numbered = []
    for character in text:
        numbered.append((character, seen[character]))
        seen[character] += 1
    return frozenset(numbered)


def _ratio(matching: int, length: int) -> float:
    return 2.0 * matching / length if length else 1.0


def length_bound(a: int, b: int) -> float:
    """The highest similarity two strings of these lengths can have."""
    return _ratio(min(a, b), a + b)


def character_bound(a: Characters, b: Characters) -> float:
    """The highest similarity two strings with these characters can have, whatever their order."""
    return _ratio(len(a & b), len(a) + len(b))


def similarity(a: str, b: str) -> float:
    """The exact value: ``difflib``'s ratio without its shortcut for frequent characters."""
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def _check(minimum: float) -> None:
    if not 0 <= minimum <= 1:
        raise ValueError(f"a similarity is between 0 and 1, not {minimum}")


def best_match(query: str, candidates: Sequence[str], minimum: float = 0.0) -> BestMatch:
    """The candidate with the highest ``similarity(candidate, query)``, at least ``minimum``.

    Of equal scores the first candidate wins.
    """
    _check(minimum)
    wanted = characters(query)
    bounds = []
    for index, candidate in enumerate(candidates):
        if length_bound(len(candidate), len(query)) >= minimum:
            bound = character_bound(characters(candidate), wanted)
            if bound >= minimum:
                bounds.append((-bound, index))
    bounds.sort()
    # SequenceMatcher keeps what it learns about the second string: the query stays there.
    matcher = SequenceMatcher(None, "", query, autojunk=False)
    best, score, exact = None, 0.0, 0
    for negative, index in bounds:
        # Sorted: whatever follows has a lower bound, or the same one and a higher index.
        if best is not None and (-negative, -index) < (score, -best):
            break
        matcher.set_seq1(candidates[index])
        value = matcher.ratio()
        exact += 1
        if value >= minimum and (best is None or (value, -index) > (score, -best)):
            best, score = index, value
    return BestMatch(best, score, exact)


def similar_pairs(items: Iterable[str], threshold: float) -> SimilarPairs:
    """Every pair whose ``similarity(items[j], items[i])`` with i < j reaches ``threshold``."""
    _check(threshold)
    texts = list(items)
    prepared = [characters(text) for text in texts]
    matcher = SequenceMatcher(None, autojunk=False)
    pairs, exact = [], 0
    for i, first in enumerate(texts):
        ready = False
        for j in range(i + 1, len(texts)):
            if length_bound(len(first), len(texts[j])) < threshold:
                continue
            if character_bound(prepared[i], prepared[j]) < threshold:
                continue
            if not ready:
                matcher.set_seq2(first)
                ready = True
            matcher.set_seq1(texts[j])
            value = matcher.ratio()
            exact += 1
            if value >= threshold:
                pairs.append((i, j, value))
    return SimilarPairs(pairs, exact)
