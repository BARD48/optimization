"""The usual way: a small string for each component, and a join."""

from __future__ import annotations

import math
from collections.abc import Sequence


def vector_text(vector: Sequence[float], *, decimals: int | None = None) -> str:
    """Return ``"[v,v,...]"``, with ``repr`` or with a fixed number of decimals."""
    parts = []
    for value in vector:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("a component is NaN or infinite")
        parts.append(repr(number) if decimals is None else f"{number:.{decimals}f}")
    return "[" + ",".join(parts) + "]"
