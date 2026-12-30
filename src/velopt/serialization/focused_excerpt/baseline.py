"""The usual way: the beginning of the text."""

from __future__ import annotations

from collections.abc import Iterable

from velopt.serialization.focused_excerpt.optimized import FocusedExcerpt


def head(
    text: str, words: str | Iterable[str], budget: int, *, mark: str = " ... "
) -> FocusedExcerpt:
    """The first characters and a mark. The words are not looked at."""
    if len(text) <= budget:
        return FocusedExcerpt(text, ((0, len(text)),) if text else (), False)
    end = budget - len(mark.rstrip())
    return FocusedExcerpt(text[:end] + mark.rstrip(), ((0, end),), False)
