"""The usual way: a translation table, looked up for each character."""

from __future__ import annotations

from collections.abc import Callable, Mapping


def letter_folder(letters: Mapping[str, str]) -> Callable[[str], str]:
    """Return a function that translates a text with a prepared table."""
    table = str.maketrans(dict(letters))
    return lambda text: text.translate(table)


def fold_letters(text: str, letters: Mapping[str, str]) -> str:
    """Replace single characters in one text."""
    return letter_folder(letters)(text)
