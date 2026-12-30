"""The usual way: count every difference, then compare the count with the limit."""

from __future__ import annotations

from collections.abc import Sequence
from operator import ne
from typing import Any


def within_mismatches(a: Sequence[Any], b: Sequence[Any], limit: int) -> bool:
    """Whether ``a`` and ``b`` have at most ``limit`` mismatches."""
    return sum(map(ne, a, b)) + abs(len(a) - len(b)) <= limit
