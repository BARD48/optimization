"""How many hits would caches of sixteen sizes have? Sixteen caches against one pass."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.cache_value_bound.baseline import measured_hits
from velopt.measurement.cache_value_bound.optimized import cache_ceiling


@dataclass(frozen=True)
class Log:
    keys: list[int]
    sizes: tuple[int, ...]


@dataclass(frozen=True)
class Hits:
    by_size: dict[int | None, int]
    requests: int
    caches_built: int


def make_log(count: int, seed: int = 1) -> Log:
    """A few keys are asked often, many once."""
    pick = random.Random(seed)
    distinct = count // 4
    weights = [1 / (rank + 1) for rank in range(distinct)]
    keys = pick.choices(range(distinct), weights, k=count)
    return Log(keys, tuple(sorted({max(1, distinct * n // 32) for n in range(1, 16)})))


def _built(log: Log) -> Hits:
    sizes = (*log.sizes, None)
    return Hits(measured_hits(log.keys, sizes), len(log.keys), len(sizes))


def _bounded(log: Log) -> Hits:
    ceiling = cache_ceiling(log.keys, sizes=log.sizes)
    return Hits(dict(ceiling.hits), ceiling.requests, 0)


def _facts(hits: Hits) -> Mapping[str, float]:
    return {
        "caches_built": hits.caches_built,
        "ceiling_pct": round(100 * hits.by_size[None] / hits.requests, 1),
    }


SUITE = Suite(
    technique="measurement.cache_value_bound",
    variants=(Variant("one cache per size", _built), Variant("one pass", _bounded)),
    datasets={
        "small": lambda: make_log(1_000),
        "medium": lambda: make_log(20_000),
        "large": lambda: make_log(100_000),
    },
    equivalent=lambda a, b: a.by_size == b.by_size,
    observe=_facts,
    time_is_secondary=True,
    notes="the hits of all sizes must be the same as those of real caches",
)
