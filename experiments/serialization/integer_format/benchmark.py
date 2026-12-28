"""Coordinates and measurements written with six decimals."""

from __future__ import annotations

import random
from collections.abc import Callable

from experiments.serialization.integer_format.baseline import format_each
from experiments.serialization.integer_format.optimized import format_fixed
from velopt.bench import Suite, Variant


def _values(count: int) -> Callable[[], list[float]]:
    def make() -> list[float]:
        pick = random.Random(count)
        return [pick.uniform(-1, 1) * 10 ** pick.randint(0, 4) for _ in range(count)]

    return make


SUITE = Suite(
    technique="serialization.integer_format",
    variants=(Variant("formatter", format_each), Variant("scaled integer", format_fixed)),
    datasets={"small": _values(5_000), "medium": _values(50_000), "large": _values(500_000)},
    notes="nearly all of these values go through the integer",
)
