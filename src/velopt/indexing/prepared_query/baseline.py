"""The usual way: a scoring function of two texts, called for every candidate."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from velopt.indexing.prepared_query.optimized import MatchScore


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())


def score(query: str, item: str) -> MatchScore:
    """Compare one query with one text."""
    asked = _words(query)
    if not asked:
        return MatchScore(False, 0, 0, 0, 0.0)
    present = _words(item)
    different = set(asked)
    words = beginnings = numbers = 0
    for word in different:
        if word in present:
            if word.isdecimal():
                numbers += 1
            else:
                words += 1
        elif not word.isdecimal() and any(other.startswith(word) for other in present):
            beginnings += 1
    pattern = r"(?<!\S)" + r"(?: \S+){0,2} ".join(map(re.escape, asked)) + r"(?!\S)"
    near = re.search(pattern, " ".join(present)) is not None
    total = 4.0 * near + (2.0 * words + beginnings + 3.0 * numbers) / len(different)
    return MatchScore(near, words, beginnings, numbers, total)


def score_all(query: str, items: Iterable[str]) -> list[MatchScore]:
    """The score of every item, in the order of ``items``."""
    return [score(query, item) for item in items]
