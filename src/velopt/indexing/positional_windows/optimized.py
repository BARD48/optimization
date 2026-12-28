"""Find where word sequences occur approximately, looking only at windows that share words.

A window has the length of the pattern, and its differences are the places where the words are not
the same. If d differences are allowed, then of any d + 1 places of the pattern at least one must
be the same in the window. So the positions of the d + 1 rarest words of a pattern name every
window that can qualify, and only those are compared.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from operator import ne
from typing import NamedTuple


class SimilarWindow(NamedTuple):
    """Pattern number ``pattern`` occurs at word ``start`` with ``differences`` other words."""

    pattern: int
    start: int
    differences: int


def _candidates(
    positions: dict[str, list[int]], pattern: Sequence[str], last: int, max_differences: int
) -> Iterable[int]:
    """Every start that can have few enough differences, in ascending order."""
    if len(pattern) <= max_differences:
        return range(last + 1)  # not one shared word is needed: every window qualifies
    rarest = sorted(range(len(pattern)), key=lambda place: len(positions[pattern[place]]))
    starts = {
        position - place
        for place in rarest[: max_differences + 1]
        for position in positions[pattern[place]]
    }
    return sorted(start for start in starts if 0 <= start <= last)


def find_similar_windows(
    words: Sequence[str], patterns: Sequence[Sequence[str]], max_differences: int
) -> list[SimilarWindow]:
    """All windows of ``words`` that differ from a pattern in at most ``max_differences`` places.

    Results are ordered by pattern and then by start. A difference is another word at the same
    place; inserted and missing words are not handled. Words are compared as they are, so fold
    case before. Raises ``ValueError`` for an empty pattern or a negative ``max_differences``.
    """
    if max_differences < 0:
        raise ValueError("max_differences must not be negative")
    if not all(patterns):
        raise ValueError("a pattern must have at least one word")
    positions: dict[str, list[int]] = {word: [] for pattern in patterns for word in pattern}
    for position, word in enumerate(words):
        if word in positions:
            positions[word].append(position)

    found = []
    for number, pattern in enumerate(patterns):
        size = len(pattern)
        for start in _candidates(positions, pattern, len(words) - size, max_differences):
            differences = sum(map(ne, words[start : start + size], pattern))
            if differences <= max_differences:
                found.append(SimilarWindow(number, start, differences))
    return found
