"""Requests of several steps on a simulated clock: how long do we work after the caller has left?"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.concurrency.shared_deadline import baseline
from velopt.concurrency.shared_deadline.optimized import Deadline

STEP_TIMEOUT = 0.5
PATIENCE = 1.0

Step = Callable[[float], int]


@dataclass(frozen=True)
class Outcome:
    #: What each caller got in time, or ``None``.
    answers: list[list[int] | None]
    wasted_s: float
    late_steps: int


class Simulation:
    """A clock, and steps that take time on it and respect the timeout they are given."""

    def __init__(self, durations: list[float]) -> None:
        self.now = 0.0
        self.late_steps = 0
        self.steps = [self._step(number, seconds) for number, seconds in enumerate(durations)]

    def clock(self) -> float:
        return self.now

    def _step(self, number: int, seconds: float) -> Step:
        def step(timeout: float) -> int:
            self.late_steps += self.now >= PATIENCE
            self.now += min(seconds, timeout)
            if seconds > timeout:
                raise TimeoutError
            return number * 2

        return step


def _requests(count: int) -> list[list[float]]:
    pick = random.Random(count)
    return [[pick.uniform(0.02, 0.52) for _ in range(5)] for _ in range(count)]


def _fixed(simulation: Simulation) -> list[int]:
    return baseline.run_steps(simulation.steps, STEP_TIMEOUT)


def _shared(simulation: Simulation) -> list[int]:
    deadline = Deadline.after(PATIENCE, clock=simulation.clock)
    return [step(deadline.timeout(STEP_TIMEOUT)) for step in simulation.steps]


def _variant(handle: Callable[[Simulation], list[int]]) -> Callable[[list[list[float]]], Outcome]:
    def run(requests: list[list[float]]) -> Outcome:
        answers: list[list[int] | None] = []
        wasted, late = 0.0, 0
        for durations in requests:
            simulation = Simulation(durations)
            answer: list[int] | None
            try:
                answer = handle(simulation)
            except TimeoutError:
                answer = None
            answers.append(answer if simulation.now <= PATIENCE else None)
            wasted += max(0.0, simulation.now - PATIENCE)
            late += simulation.late_steps
        return Outcome(answers, wasted, late)

    return run


SUITE = Suite(
    technique="concurrency.shared_deadline",
    variants=(
        Variant("a timeout for each step", _variant(_fixed)),
        Variant("one deadline for all", _variant(_shared)),
    ),
    datasets={
        "small": lambda: _requests(1_000),
        "medium": lambda: _requests(4_000),
        "large": lambda: _requests(15_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "answered": sum(answer is not None for answer in outcome.answers),
        "wasted_s": round(outcome.wasted_s, 1),
        "late_steps": outcome.late_steps,
    },
    time_is_secondary=True,
    notes="wasted_s is simulated time spent after the caller had left; late_steps began after it",
)
