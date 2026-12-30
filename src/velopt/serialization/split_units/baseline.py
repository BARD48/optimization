"""The usual ways: trust that no unit is too large, or slice at fixed positions."""

from __future__ import annotations


def trust(text: str) -> list[str]:
    """One unit stays one unit. The next step finds out that it is too large."""
    return [text]


def slices(text: str, limit: int) -> list[str]:
    """The limit holds, but the cuts fall in the middle of words and sentences."""
    return [text[start : start + limit] for start in range(0, len(text), limit)]
