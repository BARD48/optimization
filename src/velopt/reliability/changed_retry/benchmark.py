"""Roots of many functions by Newton's method. For some, the usual start can never work."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from velopt.bench import Suite, Variant
from velopt.reliability.changed_retry import baseline, optimized

SETTINGS = {"start": 0.0, "steps": 60}
CHANGE = {"start": -5.0}


@dataclass(frozen=True)
class Problem:
    """``a x^3 + b x^2 + c x + d = 0``"""

    a: float
    b: float
    c: float
    d: float

    def value(self, x: float) -> float:
        return ((self.a * x + self.b) * x + self.c) * x + self.d

    def slope(self, x: float) -> float:
        return (3 * self.a * x + 2 * self.b) * x + self.c


@dataclass(frozen=True)
class Outcome:
    roots: list[float | None]
    runs: int


def _problems(count: int) -> list[Problem]:
    pick, problems = random.Random(count), []
    for _ in range(count):
        kind, size = pick.random(), pick.uniform(0.5, 2)
        if kind < 0.8:
            problems.append(Problem(1, 0, 1, -size))  # quick from everywhere
        elif kind < 0.9:
            problems.append(Problem(size**-3, 0, -2 / size, 2))  # from 0 to `size` and back
        else:
            problems.append(Problem(0, 1, 0, -size))  # flat at 0: a division by zero
    return problems


Solver = Callable[[Callable[..., float], Callable[[float], float]], float]


def _solve(solver: Solver) -> Callable[[list[Problem]], Outcome]:
    def run(problems: list[Problem]) -> Outcome:
        runs = 0
        roots: list[float | None] = []

        def newton(problem: Problem, start: float, steps: int) -> float:
            nonlocal runs
            runs += 1
            x = start
            for _ in range(steps):
                x -= problem.value(x) / problem.slope(x)
            return x

        for problem in problems:

            def signals(x: float, problem: Problem = problem) -> float:
                return float(abs(problem.value(x)) > 1e-9)

            try:
                root = solver(partial(newton, problem), signals)
            except ZeroDivisionError:
                roots.append(None)
            else:
                roots.append(None if signals(root) else root)
        return Outcome(roots, runs)

    return run


def _same_where_both_solved(expected: Outcome, result: Outcome) -> bool:
    return all(a is None or a == b for a, b in zip(expected.roots, result.roots, strict=True))


SUITE = Suite(
    technique="reliability.changed_retry",
    variants=(
        Variant(
            "the same again",
            _solve(lambda run, signals: baseline.retry_same(run, SETTINGS, signals=signals)),
        ),
        Variant(
            "one setting changed",
            _solve(
                lambda run, signals: (
                    optimized.retry_with_change(run, SETTINGS, change=CHANGE, signals=signals).value
                )
            ),
        ),
    ),
    datasets={
        "small": lambda: _problems(200),
        "medium": lambda: _problems(3000),
        "large": lambda: _problems(20_000),
    },
    equivalent=_same_where_both_solved,
    observe=lambda outcome: {"unsolved": outcome.roots.count(None), "runs": outcome.runs},
    time_is_secondary=True,
    notes="whatever the first variant solved has to have the same root in the second",
)
