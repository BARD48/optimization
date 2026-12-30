"""Replace a handful of letters with ``str.replace``, which skips over everything else.

``str.translate`` asks its table about every character of a text that is not plain ASCII. For ten
letters, ten searches in C are much less work; the right order makes the result the same.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

#: With more letters than this, one walk through a table is taken instead of a search for each.
MANY_LETTERS = 64


def _in_safe_order(letters: Mapping[str, str]) -> list[tuple[str, str]] | None:
    """The replacements in an order in which none touches the output of an earlier one.

    A letter's turn comes when its replacement holds no letter that is still waiting. If letters
    wait for each other in a circle, such as a swap, there is no such order: ``None``.
    """
    waiting = {letter: new for letter, new in letters.items() if letter != new}
    ordered: list[tuple[str, str]] = []
    while waiting:
        ready = [
            letter
            for letter, new in waiting.items()
            if not any(other in waiting and other != letter for other in new)
        ]
        if not ready:
            return None
        ordered += ((letter, waiting.pop(letter)) for letter in ready)
    return ordered


def letter_folder(letters: Mapping[str, str]) -> Callable[[str], str]:
    """Return a function that replaces single characters in a text.

    ``letters`` maps one character to a replacement of any length; an empty one deletes it. The
    result is exactly ``text.translate(str.maketrans(letters))``: all characters are replaced at
    once, and a replacement is not replaced again, even if it holds other letters of the mapping.

    A few letters are replaced one after the other in a safe order. With more than
    ``MANY_LETTERS``, or if no order is safe, the function uses ``str.translate``.

    Raises ``ValueError`` if a key is not a single character or a value is not a ``str``. The
    mapping is read once; later changes have no effect. Threads can share the function.
    """
    for letter, new in letters.items():
        if not isinstance(letter, str) or len(letter) != 1 or not isinstance(new, str):
            raise ValueError(f"expected one character and its replacement, not {letter!r}: {new!r}")
    steps = _in_safe_order(letters) if len(letters) <= MANY_LETTERS else None
    if steps is None:
        table = str.maketrans(dict(letters))
        return lambda text: text.translate(table)

    def fold(text: str) -> str:
        for letter, new in steps:
            text = text.replace(letter, new)
        return text

    return fold


def fold_letters(text: str, letters: Mapping[str, str]) -> str:
    """Replace single characters in one text: ``letter_folder(letters)(text)``.

    Checking and ordering the letters is done on every call. For many texts, keep the function that
    :func:`letter_folder` returns.
    """
    return letter_folder(letters)(text)
