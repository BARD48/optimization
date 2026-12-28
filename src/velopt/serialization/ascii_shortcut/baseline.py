"""The usual way: every text takes all the steps, whether or not it needs them."""

from __future__ import annotations

import unicodedata


def casefold_text(text: str) -> str:
    """Normalise, fold the case, and normalise again."""
    return unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", text).casefold())


def search_text(text: str) -> str:
    """Fold the case, take letters and accents apart, and leave the accents out."""
    apart = unicodedata.normalize("NFKD", casefold_text(text))
    plain = "".join(letter for letter in apart if not unicodedata.combining(letter))
    return unicodedata.normalize("NFKC", plain)
