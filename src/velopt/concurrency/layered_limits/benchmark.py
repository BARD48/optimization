"""Ordinary traffic of many users, first alone and then together with one user who floods."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.concurrency.layered_limits import baseline, optimized
from velopt.concurrency.layered_limits.optimized import LimitLayer

LAYERS = (
    LimitLayer("user", rate=5, burst=10),
    LimitLayer("customer", rate=60, burst=60),
    LimitLayer("all", rate=300, burst=300),
)
USERS, CUSTOMERS = 200, 10

Limits = baseline.WidestFirst | optimized.LimitChain
#: When a call comes, and the number of its user. User 0 is the one who floods.
Traffic = list[tuple[float, int]]


@dataclass(frozen=True)
class Outcome:
    calm: list[bool]
    ordinary: int
    ordinary_allowed: int
    flood: int
    flood_allowed: int


def _traffic(seconds: int, flood_rate: int) -> Traffic:
    pick = random.Random(seconds)
    calls = [(pick.uniform(0, seconds), pick.randrange(1, USERS)) for _ in range(100 * seconds)]
    calls += [(pick.uniform(0, seconds), 0) for _ in range(flood_rate * seconds)]
    return sorted(calls)


def _run(
    make: Callable[[Callable[[], float]], Limits],
) -> Callable[[tuple[Traffic, Traffic]], Outcome]:
    def decide(traffic: Traffic) -> list[bool]:
        now = 0.0
        limits = make(lambda: now)
        decisions = []
        for now, user in traffic:  # noqa: B007 - the clock above reads it
            keys = {"user": user, "customer": user % CUSTOMERS}
            decisions.append(limits.charge(keys).allowed)
        return decisions

    def run(both: tuple[Traffic, Traffic]) -> Outcome:
        calm, flooded = both
        decisions = decide(flooded)
        allowed = [user for (_, user), passed in zip(flooded, decisions, strict=True) if passed]
        users = [user for _, user in flooded]
        flood, flood_allowed = users.count(0), allowed.count(0)
        return Outcome(
            decide(calm), len(users) - flood, len(allowed) - flood_allowed, flood, flood_allowed
        )

    return run


def as_good(expected: Outcome, result: Outcome) -> bool:
    """The same decisions without a flood, and not fewer ordinary calls allowed during one."""
    return expected.calm == result.calm and expected.ordinary_allowed <= result.ordinary_allowed


SUITE = Suite(
    technique="concurrency.layered_limits",
    variants=(
        Variant("widest first", _run(lambda clock: baseline.WidestFirst(LAYERS, clock=clock))),
        Variant("narrowest first", _run(lambda clock: optimized.LimitChain(LAYERS, clock=clock))),
    ),
    datasets={
        "small": lambda: (_traffic(4, 0), _traffic(4, 1000)),
        "medium": lambda: (_traffic(8, 0), _traffic(8, 1500)),
        "large": lambda: (_traffic(16, 0), _traffic(16, 2000)),
    },
    equivalent=as_good,
    observe=lambda outcome: {
        "ordinary_allowed": outcome.ordinary_allowed / outcome.ordinary,
        "flood_allowed": outcome.flood_allowed / outcome.flood,
    },
    time_is_secondary=True,
    notes="shares of the calls that were allowed while one user floods; the clock is simulated",
)
