"""The recommended way without an array library: one ``math.hypot`` for each vector."""

from __future__ import annotations

import math
from collections.abc import Sequence


def normalize_pure(vectors: Sequence[Sequence[float]]) -> list[list[float]]:
    """Return the vectors with Euclidean length one; zeros stay as they are."""
    result = []
    for vector in vectors:
        if len(vector) != len(vectors[0]):
            raise ValueError("expected vectors of the same length")
        norm = math.hypot(*vector)
        if not math.isfinite(norm):
            raise ValueError("a component is NaN, infinite or too large")
        result.append([value / (norm or 1.0) for value in vector])
    return result
