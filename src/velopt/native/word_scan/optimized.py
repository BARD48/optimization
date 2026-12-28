"""Whole known words in a long text, found by compiled code where the text is plain ASCII.

In ASCII text a character is a byte, and what belongs to a word is a table of 256 entries. Compiled
code walks the text once and looks each word up in a hash table, and Python objects are made only
for the words that are found. Text with other letters needs Unicode's idea of a word, and Python's
regular expressions have it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]

_WORD = re.compile(r"\w+")
_LOWER = {code: code + 32 for code in range(ord("A"), ord("Z") + 1)}


class WordScanner:
    """Finds the words of a fixed list in any number of texts.

    A word is a longest run of characters that ``\\w`` matches: letters, digits and ``_``, of any
    alphabet. Only whole words are found, so ``art`` is not found in ``party``, and two finds never
    overlap. With ``ignore_case``, ``A`` to ``Z`` count as ``a`` to ``z``; other letters are
    compared as they are.

    Raises ``ValueError`` for an entry that is not exactly one word, and for two entries that are
    the same word; ``TypeError`` for an entry that is not a ``str``.

    A scanner does not change after it was made, so threads can share it. On ASCII text the compiled
    code works without the interpreter lock.
    """

    def __init__(self, words: Iterable[str], *, ignore_case: bool = False):
        listed = list(words)
        self._ignore_case = bool(ignore_case)
        self._numbers: dict[str, int] = {}
        for number, word in enumerate(listed):
            if not _WORD.fullmatch(word):
                raise ValueError(f"words[{number}] is not one word: {word!r}")
            first = self._numbers.setdefault(self._folded(word), number)
            if first != number:
                raise ValueError(f"words[{number}] repeats words[{first}]: {word!r}")
        self._native = None if _native is None else _native.word_scanner(listed, self._ignore_case)

    def _folded(self, word: str) -> str:
        if not self._ignore_case:
            return word
        return word.lower() if word.isascii() else word.translate(_LOWER)

    def find(self, text: str) -> list[tuple[int, int, int]]:
        """Return ``(start, end, number)`` for every known word, from left to right.

        ``text[start:end]`` is the word as it stands in the text, and ``number`` is its place in the
        list the scanner was made from. The answer is the same with and without the extension.
        """
        if self._native is not None and text.isascii():
            found = self._native.find(text)
            if found is not None:
                return found
        numbers, folded = self._numbers, self._folded
        return [
            (match.start(), match.end(), number)
            for match in _WORD.finditer(text)
            if (number := numbers.get(folded(match[0]))) is not None
        ]
