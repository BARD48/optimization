"""The usual way without a second reading: close up runs of single letters."""

from __future__ import annotations

import re

_SPACED = re.compile(r"(?<!\S)(?:[^\W\d_] ){2,}[^\W\d_](?!\w)")


def close_spaced_letters(text: str) -> str:
    """Join three or more single letters in a row, as in "t i t l e".

    It needs nothing but the text. Words torn into pieces of two or more letters stay torn, and
    neighbouring spaced words become one.
    """
    return _SPACED.sub(lambda found: found[0].replace(" ", ""), text)
