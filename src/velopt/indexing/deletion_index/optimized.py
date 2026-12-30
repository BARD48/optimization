"""Words within one edit of a given word, found without comparing it with the vocabulary.

If two words differ by one inserted, missing or replaced letter, then deleting at most one letter
from each of them can make them equal. So every word is filed under itself and under all its forms
with one letter deleted. A question looks up the same forms of the asked word, and the few words
found there are checked exactly.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator


def within_one_edit(a: str, b: str) -> bool:
    """Whether at most one inserted, missing or replaced character lies between ``a`` and ``b``."""
    if len(a) > len(b):
        a, b = b, a
    if len(b) - len(a) > 1:
        return False
    for place, (one, other) in enumerate(zip(a, b, strict=False)):
        if one != other:
            return a[place + (len(a) == len(b)) :] == b[place + 1 :]
    return True


def _with_one_deleted(word: str) -> Iterator[str]:
    yield word
    for place in range(len(word)):
        # In a run of equal letters it does not matter which one is deleted.
        if not place or word[place] != word[place - 1]:
            yield word[:place] + word[place + 1 :]


class FuzzyVocabulary:
    """A fixed set of words that finds those within one edit (Levenshtein distance 0 or 1).

    Two exchanged neighbours ("teh") are two edits and are not found. A word of n letters takes
    up to n + 1 index entries of about n letters, so memory grows with the square of the word
    length. Words with more than ``longest_indexed`` letters are therefore kept in a list that is
    compared one by one: slower, but nothing is missed.

    Does not change after it is built; threads may share it.
    """

    def __init__(self, words: Iterable[str], *, longest_indexed: int = 32) -> None:
        if longest_indexed < 0:
            raise ValueError("longest_indexed must not be negative")
        self._words = list(dict.fromkeys(words))
        self._longest_indexed = longest_indexed
        self._long: list[int] = []
        self._filed: dict[str, list[int]] = {}
        for number, word in enumerate(self._words):
            if len(word) > longest_indexed:
                self._long.append(number)
                continue
            for form in _with_one_deleted(word):
                self._filed.setdefault(form, []).append(number)

    def __len__(self) -> int:
        """The number of different words."""
        return len(self._words)

    @property
    def index_entries(self) -> int:
        """How many (form, word) entries the index holds; a measure of its size."""
        return sum(map(len, self._filed.values()))

    def find(self, word: str) -> list[str]:
        """The words of the vocabulary within one edit of ``word``, in their original order."""
        candidates: set[int] = set()
        if len(word) <= self._longest_indexed + 1:
            for form in _with_one_deleted(word):
                candidates.update(self._filed.get(form, ()))
        if len(word) >= self._longest_indexed:
            candidates.update(self._long)
        return [
            self._words[number]
            for number in sorted(candidates)
            if within_one_edit(word, self._words[number])
        ]
