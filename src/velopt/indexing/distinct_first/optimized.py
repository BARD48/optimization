"""Count transformed values, transforming each different value once."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Hashable, Iterable
from typing import TypeVar

V = TypeVar("V", bound=Hashable)
R = TypeVar("R", bound=Hashable)


def transform_counts(values: Iterable[V], transform: Callable[[V], R]) -> dict[R, int]:
    """How often each result of ``transform`` occurs, in the order in which results appear first.

    The same as counting ``transform(value)`` for every value, provided that ``transform`` depends
    on its argument alone and that equal values have equal results. ``transform`` is called once
    for each different value, in the order of first appearance. What it raises is passed on.
    """
    counts: dict[R, int] = {}
    # A Counter keeps first-seen order, so results are met in the order of the plain loop too.
    for value, times in Counter(values).items():
        result = transform(value)
        counts[result] = counts.get(result, 0) + times
    return counts
