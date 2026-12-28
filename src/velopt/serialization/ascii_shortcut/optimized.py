"""Prepare text for comparison, with a short cut for text that is plain ASCII.

Unicode normalisation, case folding and the removal of accents change nothing in ASCII text except
capital letters. CPython knows of every string whether it is ASCII, so asking costs next to nothing.
"""

from __future__ import annotations

import unicodedata


class _NoMarks(dict[int, int | None]):
    """A table for ``str.translate`` that deletes combining marks. It fills itself when asked."""

    def __missing__(self, code: int) -> int | None:
        result = None if unicodedata.combining(chr(code)) else code
        self[code] = result
        return result


_NO_MARKS = _NoMarks()


def casefold_text(text: str) -> str:
    """Return ``text`` so that spellings differing only in case or in Unicode form are equal.

    Defined as ``NFKC(casefold(NFKC(text)))``. The second normalisation is needed because case
    folding can leave a text that is not normalised. ``"Straße"`` becomes ``"strasse"``, and a
    letter with a combining accent becomes the same as the single code point. The result depends on
    the version of the Unicode data in the running Python, except for ASCII text, for which it is
    ``text.lower()``.

    Pure and safe in threads; accepts any ``str``.
    """
    if text.isascii():
        return text.lower()
    return unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", text).casefold())


def search_text(text: str) -> str:
    """Return ``casefold_text(text)`` without accents: ``"Crème"`` becomes ``"creme"``.

    Defined as NFKD of ``casefold_text(text)``, with every character of a non-zero combining class
    left out, and NFKC of what remains. Letters that are not a base letter plus an accent stay:
    ``"ı"``, ``"ø"``, ``"ł"``. In scripts where marks distinguish words, this loses meaning.

    Pure and safe in threads: the shared table only remembers what was looked up, and holds at most
    one entry for each code point.
    """
    if text.isascii():
        return text.lower()
    apart = unicodedata.normalize("NFKD", casefold_text(text))
    return unicodedata.normalize("NFKC", apart.translate(_NO_MARKS))
