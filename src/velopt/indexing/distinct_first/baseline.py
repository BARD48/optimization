"""The usual way: transform every occurrence, then count."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable
from typing import TypeVar

V = TypeVar("V", bound=Hashable)
R = TypeVar("R", bound=Hashable)


def transform_counts(values: Iterable[V], transform: Callable[[V], R]) -> dict[R, int]:
    """How often each result of ``transform`` occurs, in the order in which results appear first."""
    counts: dict[R, int] = {}
    for value in values:
        result = transform(value)
        counts[result] = counts.get(result, 0) + 1
    return counts
