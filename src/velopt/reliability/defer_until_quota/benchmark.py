"""A queue of jobs, some of whose owners have used up their allowance."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC

from velopt.bench import Suite, Variant
from velopt.reliability.defer_until_quota import Deferred, QuotaDeferral, QuotaExhausted
from velopt.reliability.defer_until_quota.baseline import run_with_retries

OWNERS = 8
ROUNDS = 2_000  # of hashing: what preparing a job costs


@dataclass
class Outcome:
    done: dict[int, str] = field(default_factory=dict)
    prepared: int = 0
    failed: int = 0
    deferred: int = 0


class _World:
    def __init__(self, jobs: int) -> None:
        pick = random.Random(5)
        self.jobs = [f"owner-{pick.randrange(OWNERS)}" for _ in range(jobs)]
        self.left = {f"owner-{n}": 0 if n % 2 else jobs for n in range(OWNERS)}
        self.outcome = Outcome()

    def step(self, number: int) -> Callable[[], str]:
        owner = self.jobs[number]

        def step() -> str:
            self.outcome.prepared += 1
            ready = hashlib.pbkdf2_hmac("sha256", owner.encode(), str(number).encode(), ROUNDS)
            if not self.left[owner]:
                raise QuotaExhausted(owner)
            self.left[owner] -= 1
            return ready.hex()

        return step


def _retry(jobs: int) -> Outcome:
    world = _World(jobs)
    for number in range(jobs):
        try:
            world.outcome.done[number] = run_with_retries(world.step(number))
        except QuotaExhausted:
            world.outcome.failed += 1
    return world.outcome


def _defer(jobs: int) -> Outcome:
    world = _World(jobs)
    gate = QuotaDeferral(world.left.get, tz=UTC, clock=lambda: 0.0)
    for number, owner in enumerate(world.jobs):
        result = gate.run(owner, world.step(number))
        if isinstance(result, Deferred):
            world.outcome.deferred += 1
        else:
            world.outcome.done[number] = result
    return world.outcome


SUITE = Suite(
    technique="reliability.defer_until_quota",
    variants=(Variant("try and retry", _retry), Variant("ask first", _defer)),
    datasets={"small": lambda: 16, "medium": lambda: 100, "large": lambda: 250},
    equivalent=lambda expected, result: expected.done == result.done,
    observe=lambda o: {"prepared": o.prepared, "failed": o.failed, "deferred": o.deferred},
)
