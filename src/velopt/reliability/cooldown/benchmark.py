"""One worker, three dependencies, one of them dead for a third of the time. Time is simulated."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.cooldown import Breaker, CoolingDown
from velopt.reliability.cooldown.baseline import AlwaysCall

TIMEOUT = 5.0


@dataclass(frozen=True)
class Task:
    number: int
    host: str
    dead: bool


@dataclass(frozen=True)
class Outcome:
    answers: list[int | None]
    sent: int
    waited: float


class _Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def _tasks(count: int) -> list[Task]:
    pick = random.Random(count)
    tasks = []
    for number in range(count):
        host = pick.choice(["alpha", "beta", "gamma"])
        tasks.append(Task(number, host, host == "beta" and count // 3 <= number < 2 * count // 3))
    return tasks


def _run(make: Callable[[_Clock], Any]) -> Callable[[list[Task]], Outcome]:
    def run(tasks: list[Task]) -> Outcome:
        clock = _Clock()
        breaker = make(clock)
        answers: list[int | None] = []
        sent, waited = 0, 0.0
        for task in tasks:
            clock.now += 1.0  # other work between two calls
            try:
                with breaker.guard(task.host):
                    sent += 1
                    cost = TIMEOUT if task.dead else 0.05
                    clock.now += cost
                    waited += cost
                    if task.dead:
                        raise TimeoutError
                    answers.append(task.number * 2)
            except (TimeoutError, CoolingDown):
                answers.append(None)  # the caller has a fallback
        return Outcome(answers, sent, waited)

    return run


def same_where_answered(expected: Outcome, result: Outcome) -> bool:
    """A refused call has no answer; every answer there is must be the right one."""
    return len(expected.answers) == len(result.answers) and all(
        ours is None or ours == theirs
        for theirs, ours in zip(expected.answers, result.answers, strict=True)
    )


SUITE = Suite(
    technique="reliability.cooldown",
    variants=(
        Variant("call every time", _run(lambda clock: AlwaysCall())),
        Variant("breaker", _run(lambda clock: Breaker(failures=3, rest=30, clock=clock))),
    ),
    datasets={
        "small": lambda: _tasks(300),
        "medium": lambda: _tasks(3_000),
        "large": lambda: _tasks(30_000),
    },
    equivalent=same_where_answered,
    observe=lambda outcome: {
        "waited_s": round(outcome.waited, 1),
        "calls_sent": outcome.sent,
        "answered": sum(answer is not None for answer in outcome.answers),
    },
    time_is_secondary=True,
    notes="simulated clock; a few answers less are the calls refused before the recovery was seen",
)
