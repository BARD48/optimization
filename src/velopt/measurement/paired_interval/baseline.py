"""The usual way: divide one mean by the other and report the result as if it were exact."""

from __future__ import annotations

from collections.abc import Sequence
from statistics import fmean


def ratio(reference: Sequence[float], candidate: Sequence[float]) -> float:
    """Mean cost of the candidate over that of the reference."""
    return fmean(candidate) / fmean(reference)
