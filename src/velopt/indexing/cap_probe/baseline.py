"""The usual way: score everything, count, and throw the scores away if there are too many."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TypeVar

from velopt.indexing.cap_probe.optimized import CappedMatches

Key = TypeVar("Key")


def matches_or_overflow(
    keys: Iterable[Key],
    cap: int,
    score: Callable[[Key], float],
    on_overflow: Callable[[], list[tuple[Key, float]]],
) -> CappedMatches[Key]:
    """Score all candidates; if they turn out to be more than ``cap``, take the other path."""
    scored = [(key, score(key)) for key in keys]
    if len(scored) > cap:
        return CappedMatches(on_overflow(), True, len(scored))
    return CappedMatches(scored, False, len(scored))
