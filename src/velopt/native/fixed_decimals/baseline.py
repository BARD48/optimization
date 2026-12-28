"""The usual way: format each number, then join the pieces."""

from __future__ import annotations

import math
from collections.abc import Iterable


def format_fixed(values: Iterable[float], decimals: int = 6, separator: str = ",") -> str:
    """One format call and one small string for each number."""
    pieces = []
    for place, value in enumerate(values):
        if not math.isfinite(value):
            raise ValueError(f"values[{place}] is {value}, which has no decimals")
        pieces.append(f"{value:.{decimals}f}")
    return separator.join(pieces)
