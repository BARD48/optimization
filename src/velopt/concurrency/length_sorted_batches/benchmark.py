"""Texts of very different length, for a computation that works on filled-up rectangles."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.concurrency.length_sorted_batches import baseline, optimized

BUDGET = 16_384
#: Maps 0, the padding, to 0, so that the padding costs time and does not change the result.
_WEIGHTS = bytes(number * 7 % 251 for number in range(256))


@dataclass(frozen=True)
class Outcome:
    results: list[int]
    cells: int
    batches: int


def _texts(count: int) -> list[bytes]:
    pick = random.Random(count)
    return [
        pick.randbytes(min(2000, 1 + int(pick.expovariate(1 / 60) ** 1.2))) for _ in range(count)
    ]


def _run(mapped: Callable[..., Iterator[int]], **options: int) -> Callable[[list[bytes]], Outcome]:
    def run(texts: list[bytes]) -> Outcome:
        cells = batches = 0

        def compute(batch: list[bytes]) -> list[int]:
            nonlocal cells, batches
            longest = max(map(len, batch))
            cells += longest * len(batch)
            batches += 1
            return [sum(text.ljust(longest, b"\0").translate(_WEIGHTS)) for text in batch]

        results = list(mapped(compute, texts, budget=BUDGET, **options))
        return Outcome(results, cells, batches)

    return run


SUITE = Suite(
    technique="concurrency.length_sorted_batches",
    variants=(
        Variant("as they come", _run(baseline.map_in_order)),
        Variant("sorted, window 256", _run(optimized.map_by_length, window=256)),
        Variant("sorted, window 4096", _run(optimized.map_by_length, window=4096)),
    ),
    datasets={
        "small": lambda: _texts(1000),
        "medium": lambda: _texts(10_000),
        "large": lambda: _texts(50_000),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {"padded_cells": outcome.cells, "batches": outcome.batches},
    notes=f"at most {BUDGET} cells in a batch; the time of the computation grows with the cells",
)
