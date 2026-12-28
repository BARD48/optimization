"""Total over requests against cost per success, on services whose true cost is known."""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.cost_per_success import baseline, optimized


@dataclass(frozen=True)
class Service:
    readings: tuple[optimized.CounterReading, ...]
    requests: float
    idle_per_second: float
    truth: float


@dataclass(frozen=True)
class Answers:
    simple: tuple[float, ...]
    real: tuple[float, ...]
    truth: tuple[float, ...]


def _service(seed: int, readings: int, simple: bool) -> Service:
    """``simple``: no failures, no idle use, no restart, and counters that begin at zero."""
    pick = random.Random(f"{seed}-{simple}")
    cost, idle = pick.uniform(0.01, 0.1), 0.0 if simple else pick.uniform(0.05, 0.5)
    used, successes, requests = (0.0, 0.0, 0.0) if simple else (pick.uniform(50, 500), 1e4, 2e4)
    made = [optimized.CounterReading(0.0, used, successes)]
    restarts = set() if simple else {readings // 3, readings // 2}
    for number in range(1, readings):
        if number in restarts:
            used = successes = 0.0
        done = pick.randint(50, 150)
        used += done * cost + 10 * idle
        successes += done
        requests += done if simple else done * 1.5
        made.append(optimized.CounterReading(10.0 * number, used, successes))
    return Service(tuple(made), requests, idle, cost)


def _data(services: int, readings: int) -> tuple[list[Service], list[Service]]:
    simple = [_service(seed, readings, True) for seed in range(services)]
    return simple, [_service(seed, readings, False) for seed in range(services)]


def _per_request(data: tuple[list[Service], list[Service]]) -> Answers:
    simple, real = (
        tuple(baseline.cost_per_request(s.readings[-1].used, s.requests) for s in group)
        for group in data
    )
    return Answers(simple, real, tuple(service.truth for service in data[1]))


def _per_success(data: tuple[list[Service], list[Service]]) -> Answers:
    simple, real = (
        tuple(
            optimized.cost_per_success(s.readings, idle_per_second=s.idle_per_second).cost
            or math.nan
            for s in group
        )
        for group in data
    )
    return Answers(simple, real, tuple(service.truth for service in data[1]))


def same_when_simple(expected: Answers, result: Answers) -> bool:
    """Without failures, idle use and restarts both must find the same cost."""
    return len(expected.simple) == len(result.simple) and all(
        math.isclose(a, b, rel_tol=1e-9)
        for a, b in zip(expected.simple, result.simple, strict=True)
    )


def _facts(answers: Answers) -> Mapping[str, float]:
    errors = [abs(a / t - 1) for a, t in zip(answers.real, answers.truth, strict=True)]
    return {"worst_error_pct": round(100 * max(errors), 2)}


SUITE = Suite(
    technique="measurement.cost_per_success",
    variants=(Variant("total / requests", _per_request), Variant("per success", _per_success)),
    datasets={
        "small": lambda: _data(20, 100),
        "medium": lambda: _data(100, 500),
        "large": lambda: _data(100, 5_000),
    },
    equivalent=same_when_simple,
    observe=_facts,
    time_is_secondary=True,
    notes="worst_error_pct: with failures, idle use, restarts and counters that did not begin at 0",
)
