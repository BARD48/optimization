"""A quiet hour, and then replicas that restart, join, leave and miss readings."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.rate_from_counters import baseline, optimized

INTERVAL = 10.0


@dataclass(frozen=True)
class Tick:
    """What the replicas report, and how much the ones that report really counted meanwhile."""

    readings: dict[str, float]
    truth: float


def simulate(ticks: int, *, trouble: float, seed: int = 1, replicas: int = 8) -> list[Tick]:
    """``trouble`` is the chance of a restart, of a missed reading and of a change of the fleet."""
    rng = random.Random(seed)
    counters = {f"replica-{number}": float(rng.randrange(10**6)) for number in range(replicas)}
    names, result = replicas, []
    for _ in range(ticks):
        truth, readings = 0.0, {}
        for name in counters:
            restarts, counted = rng.random() < trouble, float(rng.randrange(50, 150))
            if restarts:
                counters[name] = 0.0
            counters[name] += counted
            truth += counted
            if rng.random() >= trouble:
                readings[name] = counters[name]
        if rng.random() < trouble and len(counters) > 2:
            del counters[rng.choice(list(counters))]
        if rng.random() < trouble:
            counters[f"replica-{names}"] = float(rng.randrange(10**6))
            names += 1
        result.append(Tick(readings, truth))
    return result


@dataclass(frozen=True)
class Workload:
    quiet: list[Tick]
    troubled: list[Tick]


def make_workload(ticks: int) -> Workload:
    return Workload(simulate(ticks, trouble=0.0), simulate(ticks, trouble=0.02))


@dataclass(frozen=True)
class Rates:
    quiet: list[float | None]
    mean_error: float


def _rates(workload: Workload, make: Callable[[], Callable[..., float | None]]) -> Rates:
    update = make()
    quiet = [update(tick.readings, number * INTERVAL) for number, tick in enumerate(workload.quiet)]
    update, errors = make(), []
    for number, tick in enumerate(workload.troubled):
        rate = update(tick.readings, number * INTERVAL)
        if rate is not None:
            errors.append(abs(rate - tick.truth / INTERVAL) / (tick.truth / INTERVAL))
    return Rates(quiet, 100 * sum(errors) / len(errors))


def _of_sum(workload: Workload) -> Rates:
    return _rates(workload, lambda: baseline.RateOfSum().update)


def _by_replica(workload: Workload) -> Rates:
    def make() -> Callable[..., float | None]:
        rate = optimized.CounterRate()
        return lambda readings, at: rate.update(readings, at).per_second

    return _rates(workload, make)


def same_when_quiet(expected: Rates, result: Rates) -> bool:
    """Both must agree as long as nothing restarts; what happens after that is observed."""
    pairs = list(zip(expected.quiet, result.quiet, strict=True))
    return pairs[0] == (None, None) and all(
        old is not None and new is not None and math.isclose(old, new, rel_tol=1e-9)
        for old, new in pairs[1:]
    )


def _facts(rates: Rates) -> Mapping[str, float]:
    return {"mean_error_percent": round(rates.mean_error, 1)}


SUITE = Suite(
    technique="measurement.rate_from_counters",
    variants=(
        Variant("difference of the sum", _of_sum),
        Variant("differences by replica", _by_replica),
    ),
    datasets={
        "small": lambda: make_workload(500),
        "medium": lambda: make_workload(3_000),
        "large": lambda: make_workload(10_000),
    },
    equivalent=same_when_quiet,
    observe=_facts,
    time_is_secondary=True,
    notes="mean_error_percent: distance from the true rate while replicas restart, join and leave",
)
