"""Build many small objects under different settings of the collector."""

from __future__ import annotations

import gc
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any

from experiments.memory.collector_tuning import baseline, optimized
from velopt.bench import Suite, Variant


def _collections() -> int:
    return sum(generation["collections"] for generation in gc.get_stats())


def _build(count: int) -> list[dict[str, Any]]:
    return [{"id": n, "tags": [n % 7, n % 11], "at": (n, n + 1)} for n in range(count)]


def _use(settings: Callable[[], AbstractContextManager[None]]) -> Callable[[int], dict[str, Any]]:
    def run(count: int) -> dict[str, Any]:
        start = _collections()
        with settings():
            table = _build(count)
        return {"table": table, "collections": _collections() - start}

    return run


SUITE = Suite(
    technique="memory.collector_tuning",
    variants=(
        Variant("default settings", _use(baseline.default_collector)),
        Variant("threshold 100000", _use(optimized.tuned_collector)),
        Variant("threshold and freeze", _use(lambda: optimized.tuned_collector(freeze=True))),
        Variant("threshold 0", _use(lambda: optimized.tuned_collector(0))),
    ),
    datasets={
        "small": lambda: 10_000,
        "medium": lambda: 50_000,
        "large": lambda: 200_000,
    },
    equivalent=lambda expected, result: expected["table"] == result["table"],
    observe=lambda result: {"collections": result["collections"]},
    notes="one collection follows when the settings are restored; freeing the table is timed too",
)
