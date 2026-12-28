"""How alike are two texts? Ask the cheap question first.

A sequence matcher looks for common pieces of two texts, and its work can grow with the square of
their length, also when the two are the same. In many jobs (a page read twice, a document checked
again) most pairs are equal, and comparing two strings for equality is nearly free.
"""

from __future__ import annotations

from difflib import SequenceMatcher


def text_similarity(a: str, b: str) -> float:
    """Return a similarity from 0.0 (nothing in common) to 1.0 (equal).

    Exactly ``SequenceMatcher(None, a, b, autojunk=False).ratio()`` for every pair; equal and empty
    texts are answered without the matcher. Texts are compared sign by sign as they are: case,
    spaces and Unicode forms count. The function keeps no state and is safe in any thread.
    """
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()
