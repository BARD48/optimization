"""The usual way: every word against every word of the text, with every ending."""

from __future__ import annotations

from collections.abc import Collection, Iterable


def is_variant(word: str, other: str, suffixes: Iterable[str], min_stem: int = 3) -> bool:
    """Whether the words are equal, or one is the other with one of the endings."""
    if word == other:
        return True
    shorter, longer = sorted((word, other), key=len)
    if len(shorter) < min_stem or not longer.startswith(shorter):
        return False
    return any(len(longer) == len(shorter) + len(s) and longer.endswith(s) for s in suffixes)


def matches(
    words: Iterable[str],
    text_words: Collection[str],
    suffixes: Collection[str],
    min_stem: int = 3,
) -> set[tuple[str, str]]:
    """Every matching pair (word, word of the text)."""
    return {
        (word, other)
        for word in words
        for other in text_words
        if is_variant(word, other, suffixes, min_stem)
    }
