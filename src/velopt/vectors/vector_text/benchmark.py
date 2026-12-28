"""One string for each component, or one template for the whole vector."""

from __future__ import annotations

from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors
from velopt.vectors.vector_text import baseline, optimized

#: Vectors, and the digits after the point (``None`` for the shortest exact text).
Case = tuple[list[list[float]], int | None]


def _write(write: Callable[..., str]) -> Callable[[Case], list[str]]:
    return lambda case: [write(vector, decimals=case[1]) for vector in case[0]]


SUITE = Suite(
    technique="vectors.vector_text",
    variants=(
        Variant("one string each", _write(baseline.vector_text)),
        Variant("one template", _write(optimized.vector_text)),
    ),
    datasets={
        "small": lambda: (vectors(8, 768), 6),
        "medium": lambda: (vectors(200, 1024), 6),
        "large": lambda: (vectors(1000, 1536), 6),
        "exact": lambda: (vectors(200, 1024), None),
        "short": lambda: (vectors(5000, 3), 6),
    },
    notes="'exact' writes the shortest digits that read back, whose search dominates the time",
)
