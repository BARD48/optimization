"""The usual way: add up the squares in a loop, then divide."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence


def normalize(vector: Sequence[float]) -> list[float]:
    """Return the vector with length one; zeros stay as they are."""
    total = 0.0
    for value in vector:
        if not math.isfinite(value):
            raise ValueError("a component is NaN or infinite")
        total += value * value
    norm = math.sqrt(total)
    if norm == 0:
        return [float(value) for value in vector]
    return [value / norm for value in vector]


def normalize_batch(vectors: Iterable[Sequence[float]]) -> list[list[float]]:
    """Normalise one vector after the other. All must have the same length."""
    rows = list(vectors)
    if any(len(row) != len(rows[0]) for row in rows):
        raise ValueError("the vectors have different lengths")
    return [normalize(row) for row in rows]
