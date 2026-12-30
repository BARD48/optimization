"""Operations with a known cost on a made-up system, some of which leave work for later."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.deferred_work_window.baseline import cost_of_call
from velopt.measurement.deferred_work_window.optimized import settled_cost

IDLE = 0.02  #: processor seconds a second that the system uses anyway


@dataclass(frozen=True)
class Operation:
    at_once: float
    later: float
    delay: float


class System:
    """Made-up time and a made-up counter. Delayed work is used up when its moment comes."""

    def __init__(self) -> None:
        self.now = self.used = 0.0
        self._due: list[tuple[float, float]] = []

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        self.used += IDLE * seconds
        self.used += sum(cost for at, cost in self._due if at <= self.now)
        self._due = [job for job in self._due if job[0] > self.now]

    def run(self, operation: Operation) -> None:
        self.used += operation.at_once
        if operation.later:
            self._due.append((self.now + operation.delay, operation.later))


@dataclass(frozen=True)
class Costs:
    plain: tuple[float, ...]  #: of operations without delayed work
    found: float
    true: float


def make_operations(count: int, seed: int = 1) -> list[Operation]:
    pick = random.Random(seed)
    return [
        Operation(
            at_once=pick.uniform(0.001, 0.01),
            later=pick.uniform(0.01, 0.05) if number % 2 else 0.0,
            delay=pick.uniform(0.05, 0.6),
        )
        for number in range(count)
    ]


def _all(cost: Callable[[System, Operation], float | None]) -> Callable[[list[Operation]], Costs]:
    def run(operations: list[Operation]) -> Costs:
        costs = []
        for operation in operations:
            costs.append(cost(System(), operation) or 0.0)
        return Costs(
            tuple(round(c, 9) for c, o in zip(costs, operations, strict=True) if not o.later),
            sum(costs),
            sum(o.at_once + o.later for o in operations),
        )

    return run


def _call(system: System, operation: Operation) -> float:
    return cost_of_call(lambda: system.run(operation), lambda: system.used)[1]


def _settled(system: System, operation: Operation) -> float | None:
    return settled_cost(
        lambda: system.run(operation),
        lambda: system.used,
        window=1.0,
        tolerance=1e-9,
        clock=lambda: system.now,
        sleep=system.sleep,
    ).cost


def _facts(costs: Costs) -> Mapping[str, float]:
    return {"cost_found_pct": round(100 * costs.found / costs.true, 1)}


SUITE = Suite(
    technique="measurement.deferred_work_window",
    variants=(
        Variant("until it returns", _all(_call)),
        Variant("until it settles", _all(_settled)),
    ),
    datasets={
        "small": lambda: make_operations(400),
        "medium": lambda: make_operations(4_000),
        "large": lambda: make_operations(20_000),
    },
    equivalent=lambda a, b: a.plain == b.plain,
    observe=_facts,
    time_is_secondary=True,
    notes="operations without delayed work must cost the same in both; 100 % is the true cost",
)
