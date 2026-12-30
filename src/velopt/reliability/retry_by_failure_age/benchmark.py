"""Calls to a service that has hiccups all the time and is overloaded for a while."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.retry_by_failure_age import baseline, optimized

TIME_LIMIT = 5.0

#: For each call what it will meet: "fine", "hiccup" or "overload".
Calls = list[str]


@dataclass(frozen=True)
class Outcome:
    answers: list[int | None]
    attempts: int
    during_overload: int
    seconds: float


def _calls(count: int) -> Calls:
    pick = random.Random(count)
    return [
        "overload"
        if count * 0.4 < number < count * 0.6
        else pick.choices(("fine", "hiccup"), (0.95, 0.05))[0]
        for number in range(count)
    ]


def _send(
    retry: Callable[[Callable[[float], int], Callable[[], float], Callable[[float], None]], int],
) -> Callable[[Calls], Outcome]:
    def run(calls: Calls) -> Outcome:
        now, attempts, during_overload = 0.0, 0, 0
        answers: list[int | None] = []

        def sleep(seconds: float) -> None:
            nonlocal now
            now += seconds

        for number, kind in enumerate(calls):
            tried = 0

            def service(left: float, number: int = number, kind: str = kind) -> int:
                nonlocal attempts, during_overload, tried
                attempts += 1
                tried += 1
                if kind == "overload":
                    during_overload += 1
                    sleep(min(left, TIME_LIMIT))
                    raise TimeoutError("no answer in time")
                if kind == "hiccup" and tried == 1:
                    sleep(0.02)
                    raise ConnectionResetError("cut off")
                sleep(0.1)
                return number * number

            try:
                answers.append(retry(service, lambda: now, sleep))
            except TimeoutError:
                answers.append(None)
        return Outcome(answers, attempts, during_overload, now)

    return run


SUITE = Suite(
    technique="reliability.retry_by_failure_age",
    variants=(
        Variant(
            "repeat every failure",
            _send(
                lambda call, clock, sleep: baseline.retry_every_failure(call, total=30, sleep=sleep)
            ),
        ),
        Variant(
            "repeat quick ones",
            _send(
                lambda call, clock, sleep: optimized.retry_quick_failures(
                    call, repeatable=True, total=30, clock=clock, sleep=sleep
                )
            ),
        ),
    ),
    datasets={
        "small": lambda: _calls(1000),
        "medium": lambda: _calls(10_000),
        "large": lambda: _calls(50_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "attempts": outcome.attempts,
        "during_overload": outcome.during_overload,
        "simulated_s": outcome.seconds,
    },
    time_is_secondary=True,
    notes="a fifth of the calls meets an overloaded service and gets no answer in either variant",
)
