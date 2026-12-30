"""The usual way: score all outputs of both versions and subtract the means."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Mapping
from statistics import fmean
from typing import TypeVar

K = TypeVar("K", bound=Hashable)
T = TypeVar("T")


def compare_all(
    before: Mapping[K, T], after: Mapping[K, T], score: Callable[[K, T], float]
) -> float:
    """Mean score after minus mean score before."""
    old = fmean(score(case, output) for case, output in before.items())
    return fmean(score(case, output) for case, output in after.items()) - old
