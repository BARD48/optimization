"""The usual way: read until the generator stops by itself or reaches its limit."""

from __future__ import annotations

from collections.abc import Iterable

from velopt.documents.broken_unit_stop.optimized import JudgedText


def read_all(chunks: Iterable[str]) -> JudgedText:
    """Keep everything, sound or not."""
    text = "".join(chunks)
    return JudgedText(text, None, len(text))
