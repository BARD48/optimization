"""A list that grows against rings of fixed size, for the same stream of samples."""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.ring_samples import baseline, optimized

CAPACITY, FOLD, LEVELS = 500, 20, 3  # enough for 200,000 samples on the last level


@dataclass(frozen=True)
class Kept:
    newest: tuple[tuple[float, float], ...]
    low: float
    high: float
    mean: float
    rows: int


def _values(count: int, seed: int = 1) -> list[float]:
    pick = random.Random(seed)
    return [pick.lognormvariate(3, 1) for _ in range(count)]


def _list(values: list[float]) -> Kept:
    sampler = baseline.ListSampler(float)
    for at, value in enumerate(values):
        sampler.add(at, value)
    seen = [value for _, value in sampler.samples]
    return Kept(
        tuple(sampler.samples[-CAPACITY:]),
        min(seen),
        max(seen),
        math.fsum(seen) / len(seen),
        len(seen),
    )


def _rings(values: list[float]) -> Kept:
    sampler = optimized.RingSampler(float, capacity=CAPACITY, fold=FOLD, levels=LEVELS)
    for at, value in enumerate(values):
        sampler.add(at, value)
    everything = sampler.history(LEVELS - 1)
    return Kept(
        tuple(sampler.recent()),
        min(row.low for row in everything),
        max(row.high for row in everything),
        math.fsum(row.total for row in everything) / sum(row.count for row in everything),
        sum(len(sampler.history(level)) for level in range(LEVELS)),
    )


def same_story(expected: Kept, result: Kept) -> bool:
    """The newest samples exactly, and the lowest, highest and mean value of the whole time."""
    return (
        expected.newest == result.newest
        and (expected.low, expected.high) == (result.low, result.high)
        and math.isclose(expected.mean, result.mean, rel_tol=1e-9)
    )


def _facts(kept: Kept) -> Mapping[str, float]:
    return {"rows_kept": kept.rows}


SUITE = Suite(
    technique="measurement.ring_samples",
    variants=(Variant("growing list", _list), Variant("folding rings", _rings)),
    datasets={
        "small": lambda: _values(5_000),
        "medium": lambda: _values(50_000),
        "large": lambda: _values(150_000),
    },
    equivalent=same_story,
    observe=_facts,
    time_is_secondary=True,
    notes="rows_kept stops growing for the rings; each sample costs them more time than an append",
)
