"""A job of several steps that is interrupted twice before it gets through."""

from __future__ import annotations

import hashlib
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.resumable_steps import StepLog
from velopt.reliability.resumable_steps.baseline import run_all


class Interrupted(Exception):
    """Stands for a crash or a restart of the service."""


@dataclass(frozen=True)
class Plan:
    steps: int
    rounds: int  # of hashing per step
    interrupted_in: tuple[int, ...]


@dataclass(frozen=True)
class Outcome:
    result: str
    steps_run: int


class _Job:
    """The steps, with a counter and the interruptions built in."""

    def __init__(self, plan: Plan) -> None:
        self.plan = plan
        self.left = list(plan.interrupted_in)
        self.run = 0
        self.steps = [(f"step-{n}", self._step(n)) for n in range(plan.steps)]

    def _step(self, number: int) -> Callable[[str], str]:
        def step(state: str) -> str:
            self.run += 1
            if self.left and self.left[0] == number:
                del self.left[0]
                raise Interrupted
            salt = str(number).encode()
            return hashlib.pbkdf2_hmac("sha256", state.encode(), salt, self.plan.rounds).hex()

        return step


def _until_done(job: _Job, attempt: Callable[[], Any]) -> Outcome:
    while True:
        try:
            return Outcome(attempt(), job.run)
        except Interrupted:
            continue


def _from_the_top(plan: Plan) -> Outcome:
    job = _Job(plan)
    return _until_done(job, lambda: run_all(job.steps, "seed"))


def _resumed(plan: Plan) -> Outcome:
    job = _Job(plan)
    with tempfile.TemporaryDirectory() as folder, StepLog(Path(folder) / "steps.db") as log:
        return _until_done(job, lambda: log.run("job", job.steps, "seed"))


SUITE = Suite(
    technique="reliability.resumable_steps",
    variants=(Variant("from the top", _from_the_top), Variant("step log", _resumed)),
    datasets={
        "small": lambda: Plan(steps=8, rounds=1_000, interrupted_in=(4, 7)),
        "medium": lambda: Plan(steps=12, rounds=5_000, interrupted_in=(6, 11)),
        "large": lambda: Plan(steps=16, rounds=8_000, interrupted_in=(9, 15)),
    },
    equivalent=lambda expected, result: expected.result == result.result,
    observe=lambda outcome: {"steps_run": outcome.steps_run},
    notes="each step of the step log also writes to the disk; short steps do not pay for that",
)
