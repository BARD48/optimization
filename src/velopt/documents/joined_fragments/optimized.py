"""Close the gaps inside torn words, but only where another reading of the page saw the word.

The text layer of a document has the right characters and sometimes wrong spaces: letter spacing
tears "information" into "in for ma tion". A second reading, recognised from the picture of the
page, knows where words end but misreads characters. So each gives what it is good at: the second
reading only says which words exist, and every character of the result comes from the layer.

Short neighbouring pieces are joined if the joined form is a word of that vocabulary. Among all
ways of cutting a line into pieces and joined words, the one that explains the most characters as
known words wins; of equal ones, that which removes the fewest spaces. So "in to" stays apart even
though "into" is a word too.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

_HYPHENS = frozenset(("-", "\u2010", "\u00ad"))
_BREAK = re.compile(r"[^\S\n]*\r?\n[^\S\n]*")
_DEHYPHEN = re.compile(r"(?<=\w)[-\u2010\u00ad][^\S\n]*\r?\n[^\S\n]*(?=\w)")


@dataclass(frozen=True)
class Repaired:
    """The repaired text, and the pieces of the old one that were joined, as they stood."""

    text: str
    joins: tuple[str, ...]


@dataclass(frozen=True)
class Coverage:
    """``found`` of the ``of`` words of the second reading are in the layer.

    ``enough`` is ``False`` if the layer misses much of the page. With ``of == 0`` there was
    nothing to compare with, and ``share`` is 1.0.
    """

    share: float
    found: int
    of: int
    enough: bool


def _fold(text: str) -> str:
    """For comparison only."""
    return unicodedata.normalize("NFC", text).casefold()


def _in_word(sign: str) -> bool:
    return sign.isalnum() or unicodedata.category(sign).startswith("M")


def _core(token: str) -> tuple[int, int]:
    """Where the word inside a token begins and ends, without the punctuation around it."""
    start, end = 0, len(token)
    while start < end and not _in_word(token[start]):
        start += 1
    while end > start and not _in_word(token[end - 1]):
        end -= 1
    return start, end


def reading_vocabulary(reading: str) -> frozenset[str]:
    """The words of a reading, in the form in which they are compared.

    Punctuation around a word is dropped, case and composed or decomposed letters are ignored, and
    a word divided by a hyphen at a line end counts as one word without it.
    """
    words = set()
    for token in _DEHYPHEN.sub("", reading).split():
        start, end = _core(token)
        if start < end:
            words.add(_fold(token[start:end]))
    return frozenset(words)


def join_fragments(
    text: str, words: AbstractSet[str], *, short: int = 4, longest_run: int = 16
) -> Repaired:
    """Remove the spaces inside words of ``words`` that ``text`` holds in pieces.

    ``words`` is what :func:`reading_vocabulary` returns for the second reading of the same page.

    Only spaces are removed (Unicode category Zs), never a tab or a line break, and no character
    is changed or added. A join takes at most ``longest_run`` pieces, each of at most ``short``
    characters and without digits; no punctuation may stand between them. Where a line ends with a
    hyphen, the pieces on both sides may form one word; hyphen and line break stay.

    The joins are chosen together: most characters in known words, then fewest spaces removed.
    Of choices still equal, the one that leaves an earlier piece apart wins, then the shorter
    join. Time is linear in the length of the text for fixed ``short`` and ``longest_run``.

    Raises ``ValueError`` for ``short`` below 1 or ``longest_run`` below 2.
    """
    if short < 1 or longest_run < 2:
        raise ValueError("short >= 1 and longest_run >= 2 are needed")
    parts = re.split(r"(\s+)", text)
    tokens, gaps = parts[0::2], parts[1::2]
    count = len(tokens)

    cores: list[str] = []
    bounds: list[tuple[int, int]] = []
    fragment: list[bool] = []
    for token in tokens:
        start, end = _core(token)
        core = token[start:end]
        bounds.append((start, end))
        cores.append(core)
        size = len(unicodedata.normalize("NFC", core))
        fragment.append(0 < size <= short and not any(sign.isdigit() for sign in core))

    # For the gap after each token: spaces that a join would remove, or None if it must not cross.
    removable: list[int | None] = []
    for at, gap in enumerate(gaps):
        tail = tokens[at][bounds[at][1] :]
        cost: int | None = None
        if bounds[at + 1][0] == 0:
            if not tail and all(unicodedata.category(sign) == "Zs" for sign in gap):
                cost = 1
            elif tail in _HYPHENS and _BREAK.fullmatch(gap):
                cost = 0
        removable.append(cost)

    sizes = [len(_fold(core)) for core in cores]
    # best[i]: (characters in known words, minus the spaces removed) for the tokens from i on.
    best: list[tuple[int, int]] = [(0, 0)] * (count + 1)
    until = list(range(1, count + 1))  # where the piece or join that begins at i ends
    for at in range(count - 1, -1, -1):
        known = sizes[at] if _fold(cores[at]) in words else 0
        chosen = (known + best[at + 1][0], best[at + 1][1])
        length, removed = sizes[at], 0
        last = at
        while fragment[at] and last + 1 < min(count, at + longest_run):
            cost = removable[last]
            if cost is None or not fragment[last + 1]:
                break
            last += 1
            removed += cost
            length += sizes[last]
            if _fold("".join(cores[at : last + 1])) in words:
                candidate = (length + best[last + 1][0], best[last + 1][1] - removed)
                if candidate > chosen:
                    chosen, until[at] = candidate, last + 1
        best[at] = chosen

    result: list[str] = []
    joins: list[str] = []
    at = 0
    while at < count:
        end = until[at]
        piece, closed = tokens[at], False
        original = tokens[at]
        for inner in range(at, end - 1):
            original += gaps[inner] + tokens[inner + 1]
            if removable[inner]:
                closed = True
                piece += tokens[inner + 1]
            else:  # a line break after a hyphen stays
                piece += gaps[inner] + tokens[inner + 1]
        if closed:
            joins.append(original)
        result.append(piece)
        if end < count:
            result.append(gaps[end - 1])
        at = end
    return Repaired("".join(result), tuple(joins))


def check_coverage(
    text: str, words: AbstractSet[str], *, least: float = 0.6, min_length: int = 3
) -> Coverage:
    """How much of the second reading's vocabulary the layer holds.

    Words shorter than ``min_length`` are left out: they are found by chance and misread often.
    Give the repaired text, or torn words count as missing. Misreadings of the second reading
    lower the share as well, so ``least`` has to leave room for them.
    """
    if not 0 <= least <= 1 or min_length < 1:
        raise ValueError("least from 0 to 1 and min_length >= 1 are needed")
    expected = [word for word in words if len(word) >= min_length]
    layer = reading_vocabulary(text)
    found = sum(word in layer for word in expected)
    share = found / len(expected) if expected else 1.0
    return Coverage(share, found, len(expected), share >= least)
