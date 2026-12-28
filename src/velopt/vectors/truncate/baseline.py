"""The usual way: carry the full vector through every step, and cut it at the last one."""

from __future__ import annotations

import math
from collections.abc import Sequence


def _unit(vector: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        raise ValueError("a vector of zeros has no direction")
    return [value / norm for value in vector]


def truncate(vector: Sequence[float], dims: int) -> list[float]:
    """Copy and normalise all components, then keep the first ones and normalise again."""
    if not 1 <= dims <= len(vector):
        raise ValueError(f"cannot keep {dims} of {len(vector)} components")
    full = _unit([float(value) for value in vector])
    return _unit(full[:dims])
