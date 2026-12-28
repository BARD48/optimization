"""Vectors of which a quarter is wanted: cut at the end, or at the beginning."""

from __future__ import annotations

from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors
from velopt.vectors.normalize_batch.benchmark import close
from velopt.vectors.truncate import baseline, optimized

Batch = list[list[float]]


def _cut(truncate: Callable[[list[float], int], list[float]]) -> Callable[[Batch], Batch]:
    return lambda batch: [truncate(vector, len(vector) // 4) for vector in batch]


SUITE = Suite(
    technique="vectors.truncate",
    variants=(
        Variant("cut last", _cut(baseline.truncate)),
        Variant("cut first", _cut(optimized.truncate)),
    ),
    datasets={
        "small": lambda: vectors(16, 1024),
        "medium": lambda: vectors(200, 1536),
        "large": lambda: vectors(1000, 3072),
    },
    equivalent=close,
    notes="a quarter of the components is kept; equal within a relative tolerance of 1e-12",
)
