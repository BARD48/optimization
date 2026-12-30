"""Repair a text in one pass: after each replacement go on behind it, never from the start."""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple


class Repair(NamedTuple):
    """Put ``text`` in the place of the characters from ``start`` to ``end`` (exclusive)."""

    start: int
    end: int
    text: str


def replace_forward(text: str, find: Callable[[str, int], Repair | None]) -> tuple[str, int]:
    """Apply every repair that ``find`` names, from left to right; return text and their number.

    ``find(text, position)`` returns the first repair at or after ``position``, or ``None``. It
    always gets the original text, never one that is partly repaired. An insertion has ``start ==
    end``. After it, the search goes on one character further, so every step makes progress and
    the function ends for any ``find``: there is at most one repair per character, plus one.

    What a repair inserts is not searched again, nor is the character behind an insertion. If one
    place needs both an insertion and a replacement, ``find`` returns them as one repair.
    Raises ``ValueError`` for a repair that lies before ``position`` or outside the text.
    """
    pieces: list[str] = []
    copied = position = count = 0
    while position <= len(text):
        repair = find(text, position)
        if repair is None:
            break
        start, end, new = repair
        if not position <= start <= end <= len(text):
            raise ValueError(f"the repair {start} to {end} is not between {position} and the end")
        pieces += (text[copied:start], new)
        copied = end
        position = end if end > start else end + 1
        count += 1
    pieces.append(text[copied:])
    return "".join(pieces), count
