"""The usual way: the standard library's sequence matcher."""

from __future__ import annotations

from difflib import Match, SequenceMatcher


def similarity(a: str, b: str) -> float:
    """``autojunk=False``, because the default can miss that long texts are nearly equal."""
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def matching_blocks(a: str, b: str) -> list[Match]:
    return SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
