"""The same job over and over on a simulated machine that slows down and recovers."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.measurement.reference_work.baseline import timed_run
from velopt.measurement.reference_work.optimized import ReferenceWork, comparable

JOB = 100.0  # as much work as a hundred times the reference


class Machine:
    """A clock that moves by the work done, divided by the machine's present speed."""

    def __init__(self) -> None:
        self.now, self.speed, self.done = 0.0, 1.0, 0.0

    def clock(self) -> float:
        return self.now

    def do(self, work: float) -> None:
        self.now += work / self.speed
        self.done += work


@dataclass(frozen=True)
class Outcome:
    #: What each run returned, and how long it took.
    runs: list[tuple[int, float]]
    #: Of the runs that were accepted: the time.
    accepted: list[float]
    reference_share: float

    @property
    def worst_error(self) -> float:
        """The farthest that an accepted time lies from the true one of the unhindered machine."""
        return max(abs(seconds / JOB - 1) for seconds in self.accepted)


def make_speeds(runs: int, seed: int = 1) -> list[float]:
    """The speed at which each run ends. Now and then it changes, and stays so for some runs."""
    pick, speed, speeds = random.Random(seed), 1.0, []
    for number in range(runs):
        if number and pick.random() < 0.15:
            speed = pick.choice((1.0, 1.0, 0.95, 0.8, 0.6))
        speeds.append(speed)
    return speeds


def _through(make: Callable[[Machine], tuple[Any, Any]]) -> Callable[[list[float]], Outcome]:
    def run(speeds: list[float]) -> Outcome:
        machine = Machine()
        timed, accept = make(machine)
        runs, accepted = [], []
        for number, speed in enumerate(speeds):

            def job(number: int = number, speed: float = speed) -> int:
                machine.do(JOB / 2)
                machine.speed = speed
                machine.do(JOB / 2)
                return number * number

            record = timed(job)
            runs.append((record.result, record.seconds))
            if accept(record):
                accepted.append(record.seconds)
        return Outcome(runs, accepted, 1 - len(speeds) * JOB / machine.done)

    return run


def _trusting(machine: Machine) -> tuple[Any, Any]:
    return lambda job: timed_run(job, clock=machine.clock), lambda record: True


def _checking(machine: Machine) -> tuple[Any, Any]:
    reference = ReferenceWork(work=lambda: machine.do(1.0), repeats=1, clock=machine.clock)
    first: list[Any] = []

    def accept(record: Any) -> bool:
        if record.valid and not first:
            first.append(record)
        return bool(first) and comparable(first[0], record)

    return reference.run, accept


def agree(expected: Outcome, result: Outcome) -> bool:
    """The reference work changes neither what a run returns nor how long it seems to take."""
    return len(expected.runs) == len(result.runs) and all(
        a == b and abs(x - y) < 1e-6 * x
        for (a, x), (b, y) in zip(expected.runs, result.runs, strict=True)
    )


SUITE = Suite(
    technique="measurement.reference_work",
    variants=(
        Variant("trust every run", _through(_trusting)),
        Variant("reference work around it", _through(_checking)),
    ),
    datasets={
        "small": lambda: make_speeds(500),
        "medium": lambda: make_speeds(5_000),
        "large": lambda: make_speeds(20_000),
    },
    equivalent=agree,
    observe=lambda outcome: {
        "accepted_runs": len(outcome.accepted),
        "worst_error_pct": round(100 * outcome.worst_error, 1),
        "extra_work_pct": round(100 * outcome.reference_share, 1),
    },
    time_is_secondary=True,
    notes="the machine and its clock are simulated; the bound is 10 percent of drift",
)
