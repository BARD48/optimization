"""The usual way: read until the generator stops by itself or reaches its limit."""

from __future__ import annotations

from collections.abc import Iterable

from velopt.documents.repetition_stop.optimized import GuardedText


def read_all(chunks: Iterable[str]) -> GuardedText:
    """Keep everything, repeated or not."""
    text = "".join(chunks)
    return GuardedText(text, None, len(text))
