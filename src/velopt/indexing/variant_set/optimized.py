"""Match words with allowed endings through a set of all forms instead of pair by pair."""

from __future__ import annotations

from collections.abc import Iterable


class VariantMatcher:
    """Finds words that are equal to one of ``words`` or differ from it by one allowed ending.

    The ending may be on either side: with the suffix "s", "apple" finds "apples" and "apples"
    finds "apple". What is left without the ending must have at least ``min_stem`` letters.
    Two words with different endings ("walks", "walked") do not match each other.

    Words are compared as they are; fold case before. The matcher does not change after it is
    built, so threads may share it.
    """

    def __init__(self, words: Iterable[str], suffixes: Iterable[str], min_stem: int = 3) -> None:
        if min_stem < 1:
            raise ValueError("min_stem must be at least 1")
        endings = dict.fromkeys(suffixes)
        if "" in endings:
            raise ValueError("a suffix must not be empty")
        forms: dict[str, set[str]] = {}
        for word in dict.fromkeys(words):
            forms.setdefault(word, set()).add(word)
            for ending in endings:
                if len(word) >= min_stem:
                    forms.setdefault(word + ending, set()).add(word)
                if word.endswith(ending) and len(word) - len(ending) >= min_stem:
                    forms.setdefault(word.removesuffix(ending), set()).add(word)
        self._words_of = {form: frozenset(words) for form, words in forms.items()}

    def matches(self, text_words: Iterable[str]) -> set[tuple[str, str]]:
        """Every matching pair (word of the matcher, word of the text)."""
        found = self._words_of.keys() & text_words
        return {(word, form) for form in found for word in self._words_of[form]}

    def any(self, text_words: Iterable[str]) -> bool:
        """Whether at least one word of the text matches."""
        return not self._words_of.keys().isdisjoint(text_words)
