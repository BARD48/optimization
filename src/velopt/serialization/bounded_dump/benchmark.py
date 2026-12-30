"""The first 2000 characters of payloads: many rows, one long string, and values that fit."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.serialization.bounded_dump import baseline, optimized

LIMIT = 2000
Texts = list[tuple[str, bool]]


def _payloads(rows: int) -> list[Any]:
    many = records(rows)
    return [many, {"rows": many, "count": rows}, {"id": 1, "body": "é" * (rows * 100)}]


def _write(dump: Callable[..., tuple[str, bool]]) -> Callable[[list[Any]], Texts]:
    return lambda payloads: [dump(payload, LIMIT) for payload in payloads]


SUITE = Suite(
    technique="serialization.bounded_dump",
    variants=(
        Variant("write all, then cut", _write(baseline.dumps_limited)),
        Variant("cut, then write", _write(optimized.dumps_limited)),
    ),
    datasets={
        "small": lambda: _payloads(300),
        "medium": lambda: _payloads(5_000),
        "large": lambda: _payloads(40_000),
        "fits": lambda: records(1000),
    },
    notes="in 'fits', every value is far below the limit, so the look at its size is all extra",
)
