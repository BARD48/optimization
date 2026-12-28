"""Few different parameters instead of many, so that results can be shared.

If every client asks for a picture as wide as its window, almost no two requests are equal and a
cache of rendered pictures never hits. If the width is moved to the next of a few fixed values
first, most requests are. The result is then not exactly what was asked for: that is the price.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
from itertools import pairwise
from typing import TypeVar

N = TypeVar("N", int, float)


def snap(value: float, allowed: Sequence[N], *, never_smaller: bool = True) -> N:
    """The one of ``allowed`` to use instead of ``value``.

    ``allowed`` holds the values in ascending order. With ``never_smaller`` the result is the
    smallest one that is at least ``value``, so nothing gets too small; a value above the largest
    raises :class:`ValueError`, because no answer would be right. Without it the result is the
    nearest one, the larger of two that are equally near. A larger ``value`` never gives a smaller
    result. Pure and thread-safe.
    """
    if not allowed or allowed[0] != allowed[0] or any(not a < b for a, b in pairwise(allowed)):
        raise ValueError("allowed must hold ascending numbers, at least one")
    if value != value:
        raise ValueError("the value is not a number")
    place = bisect_left(allowed, value)
    if place == len(allowed):
        if never_smaller:
            raise ValueError(f"{value} is above the largest allowed value, {allowed[-1]}")
        return allowed[-1]
    if place > 0 and not never_smaller and value - allowed[place - 1] < allowed[place] - value:
        return allowed[place - 1]
    return allowed[place]
