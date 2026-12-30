"""Idle systems in made-up time, whose true causes of use are known."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.idle_attribution.baseline import idle_total
from velopt.measurement.idle_attribution.optimized import PeriodicProbe, attribute_idle

WINDOW = 60.0


@dataclass(frozen=True)
class Plan:
    """``rates`` per owner; a health check that runs in the first owner; use nobody counts."""

    rates: tuple[float, ...]
    check_cost: float
    check_every: float
    uncounted: float


class System:
    CALL = 0.0004  #: what reaching the system costs, whatever is asked

    def __init__(self, plan: Plan) -> None:
        self.plan, self.now, self.asked = plan, 0.0, 0.0

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def read(self) -> dict[str, float]:
        used = {f"owner {n}": rate * self.now for n, rate in enumerate(self.plan.rates)}
        used["owner 0"] += self.plan.check_cost / self.plan.check_every * self.now
        return used

    def total(self) -> float:
        return sum(self.read().values()) + self.plan.uncounted * self.now + self.asked

    def check(self) -> None:
        self.asked += self.CALL + self.plan.check_cost

    def refuse(self) -> None:
        self.asked += self.CALL


@dataclass(frozen=True)
class Outcome:
    totals: tuple[float, ...]
    explained_pct: float
    named: int


def make_plans(count: int, owners: int = 6, seed: int = 1) -> list[Plan]:
    pick = random.Random(seed)
    return [
        Plan(
            tuple(pick.uniform(0, 0.02) for _ in range(owners)),
            check_cost=pick.uniform(0.01, 0.1),
            check_every=pick.choice((1.0, 5.0, 10.0)),
            uncounted=pick.uniform(0, 0.005),
        )
        for _ in range(count)
    ]


def _total_only(plans: list[Plan]) -> Outcome:
    totals = []
    for plan in plans:
        system = System(plan)
        totals.append(
            idle_total(system.total, window=WINDOW, clock=system.clock, sleep=system.sleep)
        )
    return Outcome(tuple(round(total, 9) for total in totals), 0.0, 0)


def _attributed(plans: list[Plan]) -> Outcome:
    totals, shares, named = [], [], 0
    for plan in plans:
        system = System(plan)
        found = attribute_idle(
            system.read,
            system.total,
            window=WINDOW,
            probes={"health check": PeriodicProbe(system.check, plan.check_every, "owner 0")},
            empty=system.refuse,
            repeats=5,
            clock=system.clock,
            sleep=system.sleep,
        )
        totals.append(found.total)
        shares.append(1 - found.unexplained / found.total)
        true_price = plan.check_cost / plan.check_every
        named += abs(found.probes["health check"] - true_price) < 1e-6
    return Outcome(
        tuple(round(total, 9) for total in totals), 100 * sum(shares) / len(shares), named
    )


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {
        "explained_pct": round(outcome.explained_pct, 1),
        "health_checks_priced": outcome.named,
    }


_VARIANTS: tuple[tuple[str, Callable[[list[Plan]], Outcome]], ...] = (
    ("one total", _total_only),
    ("by owner", _attributed),
)

SUITE = Suite(
    technique="measurement.idle_attribution",
    variants=tuple(Variant(name, run) for name, run in _VARIANTS),
    datasets={
        "small": lambda: make_plans(200),
        "medium": lambda: make_plans(1_000),
        "large": lambda: make_plans(10_000),
    },
    equivalent=lambda a, b: a.totals == b.totals,
    observe=_facts,
    time_is_secondary=True,
    notes="both must find the same total; the rest of the total is stated as unexplained",
)
