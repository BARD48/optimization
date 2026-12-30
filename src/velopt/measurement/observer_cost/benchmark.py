"""One timing of instrumented code against the separated figures, on a simulated clock."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.observer_cost import baseline, optimized

#: Simulated seconds that calling anything at all takes in the timing loop.
CALL = 1e-7


@dataclass(frozen=True)
class Watched:
    work: float
    instrument: float


@dataclass(frozen=True)
class Answers:
    whole_call: tuple[float, ...]
    instrument: tuple[float, ...]
    truth: tuple[float, ...]


class SimulatedClock:
    """Moves by what each call is said to cost, plus the cost of a call as such."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def costs(self, seconds: float) -> Callable[[], None]:
        def run() -> None:
            self.now += CALL + seconds

        return run


def _cases(count: int, seed: int = 1) -> list[Watched]:
    pick = random.Random(seed)
    return [Watched(pick.uniform(5e-5, 5e-4), pick.uniform(1e-6, 1e-4)) for _ in range(count)]


def _one_timing(cases: list[Watched]) -> Answers:
    whole = []
    for case in cases:
        clock = SimulatedClock()
        whole.append(baseline.measure(clock.costs(case.work + case.instrument), clock=clock))
    # Nothing in this figure tells the instrument apart, so its share is taken to be nothing.
    return Answers(tuple(whole), (0.0,) * len(cases), tuple(case.instrument for case in cases))


def _separated(cases: list[Watched]) -> Answers:
    whole, instrument = [], []
    for case in cases:
        clock = SimulatedClock()
        found = optimized.measure_observer(
            clock.costs(case.work), clock.costs(case.work + case.instrument), clock=clock
        )
        # The empty probe is a real function: it cannot move the simulated clock.
        whole.append(found.plain + found.probe + found.cost)
        instrument.append(found.cost)
    return Answers(tuple(whole), tuple(instrument), tuple(case.instrument for case in cases))


def same_whole_call(expected: Answers, result: Answers) -> bool:
    return len(expected.whole_call) == len(result.whole_call) and all(
        math.isclose(a, b, rel_tol=1e-6)
        for a, b in zip(expected.whole_call, result.whole_call, strict=True)
    )


def _facts(answers: Answers) -> Mapping[str, float]:
    errors = [abs(a / t - 1) for a, t in zip(answers.instrument, answers.truth, strict=True)]
    return {"instrument_error_pct": round(100 * max(errors), 2)}


SUITE = Suite(
    technique="measurement.observer_cost",
    variants=(Variant("one timing", _one_timing), Variant("with, without, empty", _separated)),
    datasets={
        "small": lambda: _cases(20),
        "medium": lambda: _cases(200),
        "large": lambda: _cases(1_000),
    },
    equivalent=same_whole_call,
    observe=_facts,
    time_is_secondary=True,
    notes="instrument_error_pct: distance to the known cost of the instrument; costs are simulated",
)
