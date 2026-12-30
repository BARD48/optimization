"""A plain pool against the instrumented one, with more callers than members."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.wait_histogram import baseline, optimized

CALLERS, MEMBERS = 4, 2


@dataclass(frozen=True)
class Load:
    tasks: int
    hold: float


@dataclass(frozen=True)
class Served:
    digests: tuple[str, ...]
    acquisitions_seen: int
    wait_seen: float


def _serve(
    load: Load, pool: baseline.Pool[bytes] | optimized.InstrumentedPool[bytes]
) -> tuple[str, ...]:
    def task(number: int) -> str:
        with pool.member() as salt:
            time.sleep(load.hold)
            return hashlib.sha256(salt + number.to_bytes(4, "big")).hexdigest()

    with ThreadPoolExecutor(CALLERS) as callers:
        return tuple(callers.map(task, range(load.tasks)))


def _plain(load: Load) -> Served:
    return Served(_serve(load, baseline.Pool(lambda: b"salt", MEMBERS)), 0, 0.0)


def _instrumented(load: Load) -> Served:
    pool = optimized.InstrumentedPool(lambda: b"salt", MEMBERS)
    digests = _serve(load, pool)
    waits = pool.waits.summary()
    return Served(digests, waits.count, waits.total)


def _facts(served: Served) -> Mapping[str, float]:
    return {
        "acquisitions_seen": served.acquisitions_seen,
        "wait_seen_ms": round(1000 * served.wait_seen, 1),
    }


SUITE = Suite(
    technique="measurement.wait_histogram",
    variants=(Variant("plain pool", _plain), Variant("instrumented pool", _instrumented)),
    datasets={
        "small": lambda: Load(20, 0.001),
        "medium": lambda: Load(100, 0.001),
        "large": lambda: Load(2_000, 0.0),
    },
    equivalent=lambda a, b: a.digests == b.digests,
    observe=_facts,
    time_is_secondary=True,
    notes="wait_seen_ms: time all callers together waited for a member, as each pool reports it",
)
