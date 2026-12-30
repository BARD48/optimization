"""A list of tasks, a few of them too hard for the cheap option."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.concurrency.escalate_in_place import baseline, optimized
from velopt.concurrency.escalate_in_place.optimized import Escalation, StepReport

COST = {"cheap": 1, "strong": 5}


@dataclass(frozen=True)
class Outcome:
    solved: tuple[int, ...]
    steps: int
    cost: int


def _tasks(number: int) -> list[bool]:
    """``True`` marks a hard task. The first hard one comes late in the list."""
    pick = random.Random(number)
    return [n > number * 3 // 4 and pick.random() < 0.3 for n in range(number)]


def _step(hard: list[bool]) -> Callable[[str, list[int]], StepReport]:
    def step(option: str, solved: list[int]) -> StepReport:
        task = len(solved)
        if hard[task] and option == "cheap":
            return StepReport(failed=True)
        total = sum(ord(c) for c in f"task-{task}" * 20)  # the work of one step
        solved.append(task if total else -1)
        return StepReport(done=len(solved) == len(hard), mark=task)

    return step


def _outcome(result: Escalation[str, list[int]]) -> Outcome:
    return Outcome(tuple(result.state), len(result.used), sum(COST[o] for o in result.used))


def _restart(hard: list[bool]) -> Outcome:
    return _outcome(
        baseline.restart_stronger(
            ["cheap", "strong"], _step(hard), list, after=3, max_steps=10 * len(hard)
        )
    )


def _in_place(hard: list[bool]) -> Outcome:
    escalator: optimized.Escalator[str, list[int]] = optimized.Escalator(["cheap", "strong"])
    return _outcome(escalator.run(_step(hard), [], max_steps=10 * len(hard)))


SUITE = Suite(
    technique="concurrency.escalate_in_place",
    variants=(Variant("restart stronger", _restart), Variant("switch in place", _in_place)),
    datasets={
        "small": lambda: _tasks(100),
        "medium": lambda: _tasks(1000),
        "large": lambda: _tasks(10000),
    },
    equivalent=lambda expected, result: expected.solved == result.solved,
    observe=lambda outcome: {"steps": outcome.steps, "cost": outcome.cost},
    time_is_secondary=True,
    notes="a step of the strong option is counted as five cheap ones",
)
