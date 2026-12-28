"""The usual way: a regular expression for words, and a dictionary lookup for each match."""

from __future__ import annotations

import re
from collections.abc import Iterable

_WORD = re.compile(r"\b\w+\b")


class WordScanner:
    """Finds whole words of a fixed list. Every word of the text becomes a match and a string."""

    def __init__(self, words: Iterable[str], *, ignore_case: bool = False):
        self._fold = self._lower_ascii if ignore_case else str
        self._numbers = {self._fold(word): number for number, word in enumerate(words)}

    @staticmethod
    def _lower_ascii(word: str) -> str:
        return "".join(letter.lower() if letter.isascii() else letter for letter in word)

    def find(self, text: str) -> list[tuple[int, int, int]]:
        """Return ``(start, end, number)`` for every known word, from left to right."""
        found = []
        for match in _WORD.finditer(text):
            number = self._numbers.get(self._fold(match.group()))
            if number is not None:
                found.append((match.start(), match.end(), number))
        return found
