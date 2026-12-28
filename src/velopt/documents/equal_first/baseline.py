"""The usual way: hand every pair to the matcher."""

from __future__ import annotations

from difflib import SequenceMatcher


def text_similarity(a: str, b: str) -> float:
    """``autojunk=False``, because the default can miss that long texts are nearly equal."""
    return SequenceMatcher(None, a, b, autojunk=False).ratio()
