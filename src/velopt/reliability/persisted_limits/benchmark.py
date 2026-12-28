"""A client that is restarted again and again and has to respect limits it was never told."""

from __future__ import annotations

import random
import tempfile
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.persisted_limits.baseline import MemoryLimits
from velopt.reliability.persisted_limits.optimized import LearnedState

CEILING = 64_000


@dataclass(frozen=True)
class Load:
    real: dict[str, int]  # what each of the servers accepts
    restarts: int
    requests: int  # per life


@dataclass(frozen=True)
class Outcome:
    delivered: int
    limits: dict[str, float]
    refused: int


def _run(load: Load, start: Callable[[], MemoryLimits | LearnedState]) -> Outcome:
    delivered = refused = 0
    servers = list(load.real)
    limits = start()
    for life in range(load.restarts):
        limits = start() if life else limits
        for number in range(load.requests):
            server = servers[number % len(servers)]
            while (size := limits.get(server)) > load.real[server]:
                refused += 1
                limits.learn(server, size // 2)
            delivered += 1
    return Outcome(delivered, {server: limits.get(server) for server in servers}, refused)


def _memory(load: Load) -> Outcome:
    return _run(load, lambda: MemoryLimits(dict.fromkeys(load.real, CEILING)))


def _persisted(load: Load) -> Outcome:
    ceilings = dict.fromkeys(load.real, CEILING)
    with tempfile.TemporaryDirectory() as folder:
        return _run(load, lambda: LearnedState(folder, "client", ceilings))


def _load(servers: int, restarts: int) -> Callable[[], Load]:
    pick = random.Random(servers)
    real = {f"server-{number}": pick.randint(500, CEILING) for number in range(servers)}
    return lambda: Load(real, restarts, requests=servers * 20)


SUITE = Suite(
    technique="reliability.persisted_limits",
    variants=(Variant("in memory", _memory), Variant("persisted", _persisted)),
    datasets={"small": _load(3, 5), "medium": _load(10, 20), "large": _load(30, 50)},
    equivalent=lambda expected, result: (
        (expected.delivered, expected.limits) == (result.delivered, result.limits)
    ),
    observe=lambda outcome: {"refused": outcome.refused, "delivered": outcome.delivered},
    time_is_secondary=True,
    notes="a real refusal costs a round trip; here it costs nothing, writing the file does",
)
