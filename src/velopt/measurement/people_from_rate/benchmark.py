"""Predict the people a simulated server carries, then put that many on it."""

from __future__ import annotations

from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.people_from_rate import baseline, optimized
from velopt.measurement.people_from_rate.example import SERVICE, simulate

CLIENTS = 8


@dataclass(frozen=True)
class Scenario:
    pause: float
    seconds: float


@dataclass(frozen=True)
class Predicted:
    rate: float
    people: int
    capacity_used: float
    answer: float


def _checked(scenario: Scenario, rate: float, people: int) -> Predicted:
    carried = simulate(people, scenario.pause, seconds=scenario.seconds)
    return Predicted(rate, people, carried.rate / rate, carried.answer)


def _clients(scenario: Scenario) -> Predicted:
    rate = simulate(CLIENTS, 0.0, seconds=scenario.seconds).rate
    return _checked(scenario, rate, baseline.people_as_clients(CLIENTS))


def _estimate(scenario: Scenario) -> Predicted:
    rate = simulate(CLIENTS, 0.0, seconds=scenario.seconds).rate
    estimate = optimized.people_per_unit(
        rate,
        SERVICE,
        pauses=[scenario.pause],
        efficiency=0.8,
        saturated=True,
        within_latency_limit=True,
    )
    return _checked(scenario, rate, int(estimate.people or 0))


SUITE = Suite(
    technique="measurement.people_from_rate",
    variants=(Variant("clients as people", _clients), Variant("rate times cycle", _estimate)),
    datasets={
        "small": lambda: Scenario(5.0, 120),
        "medium": lambda: Scenario(20.0, 600),
        "large": lambda: Scenario(60.0, 1800),
    },
    equivalent=lambda a, b: a.rate == b.rate,
    observe=lambda found: {
        "people": found.people,
        "capacity_used": round(found.capacity_used, 2),
        "answer_s": round(found.answer, 2),
    },
    time_is_secondary=True,
    notes="the predicted people are then simulated against the same server",
)
