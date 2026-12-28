"""Three ways to compute the length: a loop, a generator in sum(), and math.hypot."""

from __future__ import annotations

import math

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors
from velopt.vectors.normalize_batch import baseline, optimized

Batch = list[list[float]]


def _with_sum(batch: Batch) -> Batch:
    """The short form that many programs use."""
    result = []
    for vector in batch:
        norm = math.sqrt(sum(value * value for value in vector))
        result.append([value / norm for value in vector])
    return result


def close(expected: Batch, result: Batch) -> bool:
    """Equal within 1e-12 of each component: the ways round differently in the last places."""
    return len(expected) == len(result) and all(
        len(a) == len(b)
        and all(math.isclose(x, y, rel_tol=1e-12) for x, y in zip(a, b, strict=True))
        for a, b in zip(expected, result, strict=True)
    )


SUITE = Suite(
    technique="vectors.normalize_batch",
    variants=(
        Variant("loop", baseline.normalize_batch),
        Variant("sum of a generator", _with_sum),
        Variant("math.hypot", optimized.normalize_batch),
    ),
    datasets={
        "small": lambda: vectors(16, 384),
        "medium": lambda: vectors(200, 1024),
        "large": lambda: vectors(1500, 1536),
        "short": lambda: vectors(5000, 3),
    },
    equivalent=close,
    notes="'short' has three components per vector, where the calls weigh more than the sums",
)
