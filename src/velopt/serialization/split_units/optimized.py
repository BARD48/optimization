"""Parts of a text that never exceed a limit, cut where the text itself has a border.

Work usually comes in reasonable units: a page, a paragraph, a table. Once in a while one unit is a
hundred times larger, and whatever comes next (a model, a column, a message) refuses it. Checking
the limit at one place and splitting there makes the limit a guarantee instead of a hope.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

#: From the strongest border to the weakest. A cut comes after the match, so nothing gets lost.
#: No pattern can look at the same character more than a few times, whatever the text.
_BORDERS = (
    re.compile(r"\n\s*\n"),  # paragraph
    re.compile(r"\n"),  # line
    re.compile(r"""[.!?…]["'”’»)\]]*\s+|[。！？]"""),  # sentence
    re.compile(r"\s+"),  # word
)
#: Never the first character of a part if it can be avoided: they belong to the one before.
_JOINERS = frozenset("\u200d\ufe0e\ufe0f")


def split_bounded(text: str, limit: int, *, measure: Callable[[str], int] = len) -> list[str]:
    """Parts of ``text``, in order, each with ``measure(part) <= limit``.

    ``"".join(parts) == text``: separators stay at the end of the part before the cut. No part is
    empty, and the same input always gives the same parts. A cut is made at the strongest border in
    the second half of what fits: between paragraphs, else lines, sentences, words. Only when there
    is no border at all does it fall between two characters.

    ``measure`` is called for pieces of the text, for example ``lambda piece:
    len(piece.encode())``. It should grow with the text; where it does not, parts may be shorter
    than possible, but never too large. ``ValueError`` if ``limit`` is less than one or a single
    character measures more than ``limit``. A pure function, safe in any thread.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1")
    parts: list[str] = []
    start, usual = 0, limit
    while start < len(text):
        end = _reach(text, start, limit, measure, usual)
        while True:
            if end == start:
                raise ValueError(f"the character at {start} alone exceeds the limit")
            cut = end if end == len(text) else _border(text, start, end)
            part = text[start:cut]
            if measure is len or measure(part) <= limit:
                break
            end = cut - 1  # a shorter piece can measure more, if the measure is unusual
        parts.append(part)
        usual, start = len(part), cut
    return parts


def _reach(text: str, start: int, limit: int, measure: Callable[[str], int], usual: int) -> int:
    """The end of the longest piece from ``start`` that fits; ``start`` if there is none."""
    if measure is len:
        return min(len(text), start + limit)
    fits, over, end = start, len(text) + 1, min(len(text), start + usual)
    while over - fits > 1:  # double the length until it is too much, then halve the difference
        if measure(text[start:end]) <= limit:
            fits = end
            end = min((fits + over) // 2, start + 2 * (fits - start))
        else:
            over = end
            end = (fits + over) // 2
    return fits


def _border(text: str, start: int, end: int) -> int:
    """The best place for a cut after ``start`` and not after ``end``."""
    whole = end
    while whole > start and _belongs_together(text, whole):
        whole -= 1
    if whole > start:
        end = whole
    middle, early = (start + end) // 2, 0
    for border in _BORDERS:
        cut = max((found.end() for found in border.finditer(text, start, end)), default=0)
        if cut > middle:
            return cut
        early = early or cut
    return early or end


def _belongs_together(text: str, place: int) -> bool:
    """Whether a cut at ``place`` would separate a line end or a letter from its accent."""
    before, after = text[place - 1], text[place]
    return (
        (before == "\r" and after == "\n")
        or before == "\u200d"
        or after in _JOINERS
        or unicodedata.combining(after) != 0
    )
