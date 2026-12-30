"""Set limits for many services, then let their workers run at the same time."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.memory.sizing import MIB, baseline, optimized


@dataclass(frozen=True)
class Service:
    """What was measured of a service, and what its workers took at their busiest moment."""

    fixed: int
    worker: int
    peak_workers: int
    taken: list[int]


@dataclass(frozen=True)
class Outcome:
    peak_workers: int
    limit: int
    peak: int


def _services(count: int) -> list[Service]:
    pick = random.Random(count)
    services = []
    for _ in range(count):
        worker, workers = pick.randrange(10, 400) * MIB, pick.randrange(1, 16)
        taken = [int(worker * pick.uniform(0.6, 1)) for _ in range(workers)]
        services.append(Service(pick.randrange(50, 2000) * MIB, worker, workers, taken))
    return services


def _plan(budget: Callable[..., int]) -> Callable[[list[Service]], list[Outcome]]:
    def run(services: list[Service]) -> list[Outcome]:
        return [
            Outcome(
                s.peak_workers,
                budget(s.fixed, s.worker, s.peak_workers, headroom=0),
                s.fixed + sum(s.taken),
            )
            for s in services
        ]

    return run


def _agree(expected: list[Outcome], result: list[Outcome]) -> bool:
    """With a single worker both must say the same; with more, the limit may only be higher."""
    return len(expected) == len(result) and all(
        a.limit == b.limit if a.peak_workers == 1 else a.limit < b.limit
        for a, b in zip(expected, result, strict=True)
    )


SUITE = Suite(
    technique="memory.sizing",
    variants=(
        Variant("one worker measured", _plan(baseline.container_budget)),
        Variant("peak workers", _plan(optimized.container_budget)),
    ),
    datasets={
        "small": lambda: _services(1000),
        "medium": lambda: _services(10_000),
        "large": lambda: _services(60_000),
    },
    equivalent=_agree,
    observe=lambda outcomes: {
        "services": len(outcomes),
        "over_their_limit": sum(outcome.peak > outcome.limit for outcome in outcomes),
    },
    time_is_secondary=True,
    notes="over_their_limit are services that would be killed; both agree for a single worker",
)
