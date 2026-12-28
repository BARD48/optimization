"""The usual way: add each term as it comes, and sort by the sum."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def running_sum(terms: Iterable[float]) -> float:
    """One rounding after each addition, so the last bits depend on the order of the terms."""
    total = 0.0
    for term in terms:
        total += term
    return total


def plain_key(score: float, tie: Any) -> tuple[float, Any]:
    """The highest score first. The tie-break is there, but nearly equal scores never use it."""
    return -score, tie
