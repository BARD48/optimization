"""The usual way: lay every pattern on every window of the text and count the differences."""

from __future__ import annotations

from collections.abc import Sequence
from operator import ne

from velopt.indexing.positional_windows.optimized import SimilarWindow


def find_similar_windows(
    words: Sequence[str], patterns: Sequence[Sequence[str]], max_differences: int
) -> list[SimilarWindow]:
    """All windows of ``words`` that differ from a pattern in at most ``max_differences`` places."""
    found = []
    for number, pattern in enumerate(patterns):
        size = len(pattern)
        for start in range(len(words) - size + 1):
            differences = sum(map(ne, words[start : start + size], pattern))
            if differences <= max_differences:
                found.append(SimilarWindow(number, start, differences))
    return found
