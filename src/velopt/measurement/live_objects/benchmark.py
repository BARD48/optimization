"""Objects that are closed as they should be, and then some that are only dropped."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.live_objects import baseline, optimized


class Handle:
    __slots__ = ("__weakref__", "number")

    def __init__(self, number: int) -> None:
        self.number = number


@dataclass(frozen=True)
class Plan:
    """For every new object: is it given back at once, and is it closed then or only dropped?"""

    tidy: list[bool]
    careless: list[tuple[bool, bool]]


def make_plan(objects: int) -> Plan:
    rng = random.Random(objects)
    return Plan(
        [rng.random() < 0.95 for _ in range(objects)],
        [(rng.random() < 0.95, rng.random() < 0.99) for _ in range(objects)],
    )


@dataclass(frozen=True)
class Counts:
    tidy: tuple[int, ...]
    careless: int
    truth: int

    @property
    def drift(self) -> int:
        return self.careless - self.truth


def _run(
    plan: Plan,
    opened: Callable[[Handle], object],
    closed: Callable[[], object],
    count: Callable[[], int],
) -> Counts:
    held: list[Handle] = []
    tidy = []
    for number, gives_back in enumerate(plan.tidy):
        handle = Handle(number)
        opened(handle)
        held.append(handle)
        del handle
        if gives_back:
            held.pop()
            closed()
        if number % 100 == 0:
            tidy.append(count())
    for number, (gives_back, properly) in enumerate(plan.careless):
        handle = Handle(number)
        opened(handle)
        held.append(handle)
        del handle
        if gives_back:
            held.pop()
            if properly:
                closed()
    return Counts(tuple(tidy), count(), len(held))


def _by_hand(plan: Plan) -> Counts:
    gauge = baseline.HandGauge()
    return _run(plan, lambda handle: gauge.opened(), gauge.closed, lambda: gauge.count)


def _by_reference(plan: Plan) -> Counts:
    gauge = optimized.LiveGauge[Handle]()
    return _run(plan, gauge.track, lambda: None, lambda: gauge.count)


def same_while_tidy(expected: Counts, result: Counts) -> bool:
    """As long as everything is closed both know the same; what they miss later is observed."""
    return expected.tidy == result.tidy and expected.truth == result.truth


def _facts(counts: Counts) -> Mapping[str, float]:
    return {"counted": counts.careless, "alive": counts.truth, "drift": counts.drift}


SUITE = Suite(
    technique="measurement.live_objects",
    variants=(Variant("up and down by hand", _by_hand), Variant("weak references", _by_reference)),
    datasets={
        "small": lambda: make_plan(2_000),
        "medium": lambda: make_plan(20_000),
        "large": lambda: make_plan(60_000),
    },
    equivalent=same_while_tidy,
    observe=_facts,
    time_is_secondary=True,
    notes="drift: counted minus alive after one in a hundred objects was dropped without a close",
)
