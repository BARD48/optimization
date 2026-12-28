"""Make many records from columns and read their attributes."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.memory._held import allocated_by
from velopt.memory.slotted_objects import baseline, optimized

Row = tuple[str, float, float]


def _rows(count: int) -> list[Row]:
    pick = random.Random(count)
    return [(f"sensor-{n % 50}", float(n), pick.uniform(-20, 40)) for n in range(count)]


def _use(cls: Callable[..., Any]) -> Callable[[list[Row]], tuple[list[Any], float]]:
    def run(rows: list[Row]) -> tuple[list[Any], float]:
        readings = [cls(sensor, at, value) for sensor, at, value in rows]
        return readings, sum(r.value for r in readings if r.valid and r.later_than(10))

    return run


def _facts(result: tuple[list[Any], float]) -> tuple[list[tuple[Any, ...]], float]:
    return [(r.sensor, r.at, r.value, r.valid) for r in result[0]], result[1]


def _bytes_each(result: tuple[list[Any], float]) -> dict[str, float]:
    """Counted on a thousand new records, because ``sys.getsizeof`` misses part of a plain one."""
    cls = type(result[0][0])
    return {"bytes_each": allocated_by(lambda: [cls("s", 1.5, 2.5) for _ in range(1000)]) / 1000}


SUITE = Suite(
    technique="memory.slotted_objects",
    variants=(
        Variant("attribute dictionary", _use(baseline.Reading)),
        Variant("slots", _use(optimized.Reading)),
    ),
    datasets={
        "small": lambda: _rows(5000),
        "medium": lambda: _rows(50_000),
        "large": lambda: _rows(200_000),
    },
    equivalent=lambda expected, result: _facts(expected) == _facts(result),
    observe=_bytes_each,
    time_is_secondary=True,
    notes="bytes_each is one record and its place in a list, without the values",
)
