"""Many clients fail together in a short outage; time is simulated, so nobody really waits."""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.retry_policy import Retry
from velopt.reliability.retry_policy.baseline import retry

OUTAGE = 2.0
ATTEMPTS = 12


@dataclass(frozen=True)
class Client:
    number: int
    arrives: float
    valid: bool


@dataclass(frozen=True)
class Outcome:
    answers: list[Any]
    calls: int
    worst: int  # most calls within a tenth of a second, after the first wave


class _World:
    """One client's clock, and the server's log of when it was called."""

    def __init__(self) -> None:
        self.now = 0.0
        self.log: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def serve(self, client: Client) -> int:
        self.log.append(self.now)
        if self.now < OUTAGE:
            raise ConnectionError("down")
        if not client.valid:
            raise ValueError(client.number)
        return client.number * 2


def _clients(count: int) -> list[Client]:
    pick = random.Random(count)
    return [Client(n, pick.uniform(0, 0.1), pick.random() > 0.1) for n in range(count)]


Caller = Callable[[_World, Callable[[], int]], int]


def _run(make: Callable[[], Caller]) -> Callable[[list[Client]], Outcome]:
    def run(clients: list[Client]) -> Outcome:
        world, call = _World(), make()
        answers: list[int | str] = []
        for client in clients:
            world.now = client.arrives
            try:
                answers.append(call(world, partial(world.serve, client)))
            except ValueError as error:
                answers.append(repr(error))
        waves = Counter(int(moment * 10) for moment in world.log if moment >= 0.1)
        return Outcome(answers, len(world.log), max(waves.values()))

    return run


def _fixed() -> Caller:
    return lambda world, function: retry(function, attempts=ATTEMPTS, pause=0.5, sleep=world.sleep)


def _policy() -> Caller:
    uniform = random.Random(1).random

    def call(world: _World, function: Callable[[], int]) -> int:
        policy = Retry(
            attempts=ATTEMPTS,
            total=120,
            base=0.5,
            cap=4,
            clock=lambda: world.now,
            sleep=world.sleep,
            uniform=uniform,
        )
        return policy.call(function, idempotent=True)

    return call


SUITE = Suite(
    technique="reliability.retry_policy",
    variants=(Variant("fixed pause", _run(_fixed)), Variant("retry policy", _run(_policy))),
    datasets={
        "small": lambda: _clients(100),
        "medium": lambda: _clients(1_000),
        "large": lambda: _clients(10_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"calls": outcome.calls, "worst_tenth_of_a_second": outcome.worst},
    time_is_secondary=True,
    notes="simulated clock; the wall time is only the bookkeeping",
)
