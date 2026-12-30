"""A few windows around the matching places of a text instead of its beginning.

Whoever reads with little room, a person looking at a list or a model with a limit, gets the first
characters of a long text and not the passage it was found for. The same number of characters can
show that passage, with a mark wherever something was left out.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class FocusedExcerpt:
    """``text`` as it is to be shown. ``spans`` are the shown parts, as offsets in the original."""

    text: str
    spans: tuple[tuple[int, int], ...]
    matched: bool  #: whether one of the words was found; if not, this is the beginning


def _fold_letter(letter: str) -> str:
    """Without case and accents: ``É`` becomes ``e``, ``ß`` becomes ``ss``, an accent alone goes."""
    parts = unicodedata.normalize("NFKD", unicodedata.normalize("NFKD", letter).casefold())
    return "".join(part for part in parts if not unicodedata.combining(part))


def _fold(text: str) -> tuple[str, list[int] | None]:
    """The folded text, and where each of its letters comes from; ``None`` if nothing moved."""
    if text.isascii():
        return text.lower(), None
    letters = {letter: _fold_letter(letter) for letter in set(text)}
    folded = "".join([letters[letter] for letter in text])
    if all(len(letter) == 1 for letter in letters.values()):
        return folded, None
    return folded, [*(at for at, letter in enumerate(text) for _ in letters[letter]), len(text)]


def _find(text: str, words: Iterable[str]) -> list[tuple[int, int, str]]:
    """Start and end of each word that begins with a wanted one, and which one that is."""
    wanted = {_fold(word.strip())[0] for word in words} - {""}
    if not wanted:
        return []
    longest_first = sorted(wanted, key=lambda word: (-len(word), word))
    pattern = re.compile(rf"(?<!\w)({'|'.join(map(re.escape, longest_first))})\w*")
    folded, origin = _fold(text)
    found = [(match.start(), match.end(), match[1]) for match in pattern.finditer(folded)]
    if origin is not None:
        found = [(origin[start], origin[end], word) for start, end, word in found]
    return found


def _choose(matches: list[tuple[int, int, str]], count: int, size: int) -> list[tuple[int, int]]:
    """Up to ``count`` groups of neighbouring matches, each within ``size`` characters.

    A group is preferred for the wanted words that no earlier group has, then for the number of its
    different words, then for coming first.
    """
    chosen: list[tuple[int, int]] = []
    shown: set[str] = set()
    left = matches
    while left and len(chosen) < count:
        best, best_worth = (0, 1), (-1, -1)
        inside: Counter[str] = Counter()
        end = 0
        for begin, (start, _, word) in enumerate(left):
            while end < len(left) and (end == begin or left[end][1] - start <= size):
                inside[left[end][2]] += 1
                end += 1
            worth = (len(inside.keys() - shown), len(inside))
            if worth > best_worth:
                best, best_worth = (begin, end), worth
            inside[word] -= 1
            if not inside[word]:
                del inside[word]
        group = left[best[0] : best[1]]
        shown.update(word for _, _, word in group)
        chosen.append((group[0][0], group[-1][1]))
        left = left[: best[0]] + left[best[1] :]
    return chosen


def _inside_word(text: str, at: int) -> bool:
    """Whether a cut at ``at`` would go through a word, or between a letter and its accent."""
    if not 0 < at < len(text):
        return False
    before, after = text[at - 1], text[at]
    return bool(unicodedata.combining(after)) or (
        (before.isalnum() or before == "_" or bool(unicodedata.combining(before)))
        and (after.isalnum() or after == "_")
    )


def _cut_word(text: str, first: int, end: int) -> int:
    """Where a word that has to be cut at ``end`` can be cut without losing an accent."""
    while first + 1 < end < len(text) and unicodedata.combining(text[end]):
        end -= 1
    return end


def _window(text: str, first: int, last: int, size: int) -> tuple[int, int]:
    """At most ``size`` characters with the group in the middle, cut between words."""
    if last - first >= size:
        return first, _cut_word(text, first, first + size)
    start = max(0, min(first - (size - (last - first)) // 2, len(text) - size))
    end = min(len(text), start + size)
    while start < first and (_inside_word(text, start) or text[start].isspace()):
        start += 1
    while end > last and (_inside_word(text, end) or text[end - 1].isspace()):
        end -= 1
    return start, end


def _head(text: str, budget: int, mark: str) -> FocusedExcerpt:
    end = limit = budget - len(mark.rstrip())
    while end and (_inside_word(text, end) or text[end - 1].isspace()):
        end -= 1
    end = end or _cut_word(text, 0, limit)
    return FocusedExcerpt(text[:end] + mark.rstrip(), ((0, end),), False)


def excerpt(
    text: str, words: str | Iterable[str], budget: int, *, windows: int = 3, mark: str = " ... "
) -> FocusedExcerpt:
    """At most ``budget`` characters of ``text``, taken from around the ``words``.

    A word matches the beginning of a word of the text, whatever the case and the accents: "filter"
    finds "Filters", "resume" finds "résumé". A string for ``words`` is split into its words. Up to
    ``windows`` places are shown, chosen so that as many different words as possible are seen.
    They are cut between words, joined where they meet, and ``mark`` stands wherever something was
    left out; the marks count as part of the budget.

    A text that fits is returned whole. Without a match the beginning is shown. Raises
    ``ValueError`` if ``windows`` is below 1 or ``budget`` has no room for more than two marks.
    """
    if windows < 1:
        raise ValueError("windows must be at least 1")
    if budget <= 2 * len(mark):
        raise ValueError(f"budget must be more than two marks, which are {2 * len(mark)}")
    matches = _find(text, re.findall(r"\w+", words) if isinstance(words, str) else words)
    if len(text) <= budget:
        return FocusedExcerpt(text, ((0, len(text)),) if text else (), bool(matches))
    if not matches:
        return _head(text, budget, mark)

    count = windows
    while True:
        size = (budget - (count + 1) * len(mark)) // count
        groups = _choose(matches, count, size) if size > 0 else []
        room = size > 0 and all(last - first <= size for first, last in groups)
        if count == 1 or (room and len(groups) == count):
            break
        # Fewer windows are larger: for words that are too long, or if there are fewer places.
        count = len(groups) if room else count - 1

    spans: list[tuple[int, int]] = []
    for start, end in sorted(_window(text, first, last, size) for first, last in groups):
        if spans and start <= spans[-1][1] + len(mark):  # the gap is not longer than its mark
            spans[-1] = (spans[-1][0], max(end, spans[-1][1]))
        else:
            spans.append((start, end))
    shown = mark.join(text[start:end] for start, end in spans)
    if text[: spans[0][0]].strip():
        shown = mark.lstrip() + shown
    if text[spans[-1][1] :].strip():
        shown += mark.rstrip()
    return FocusedExcerpt(shown, tuple(spans), True)
