"""Requests to partitions of which some are migrated later, while requests keep coming."""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from velopt.bench import Suite, Variant
from velopt.reliability.compatible_rollout.baseline import run_steps
from velopt.reliability.compatible_rollout.optimized import SchemaGate, SchemaTooOld

STATEMENT = 200  # rounds of a small loop, for the work of one statement


@dataclass(frozen=True)
class Traffic:
    requests: list[str]
    migrated_at: dict[str, int]  # partition -> number of the request before which it was migrated


@dataclass
class Result:
    served: Counter[str] = field(default_factory=Counter)
    refused: int = 0
    half_done: int = 0
    version_reads: int = 0


def make(partitions: int, requests: int) -> Traffic:
    rng = random.Random(29)
    names = [f"tenant-{number}" for number in range(partitions)]
    return Traffic(
        rng.choices(names, k=requests),
        {name: rng.randrange(requests) if rng.random() < 0.3 else 0 for name in names},
    )


def _statement() -> int:
    return sum(range(STATEMENT))


def _steps(done: list[str], migrated: bool) -> list[Callable[[], object]]:
    def old() -> None:
        _statement()
        done.append("a statement that both versions know")

    def new() -> None:
        if not migrated:
            raise LookupError("no such column")
        _statement()
        done.append("a statement that needs the new column")

    return [old, old, new]


def fail_late(traffic: Traffic) -> Result:
    result = Result()
    for number, partition in enumerate(traffic.requests):
        done: list[str] = []
        try:
            run_steps(_steps(done, number >= traffic.migrated_at[partition]))
            result.served[partition] += 1
        except LookupError:
            result.refused += 1
            result.half_done += bool(done)
    return result


def _gated(recheck: float) -> Callable[[Traffic], Result]:
    def run(traffic: Traffic) -> Result:
        result, number = Result(), 0

        def read_version(partition: str) -> int:
            result.version_reads += 1
            _statement()
            return 2 if number >= traffic.migrated_at[partition] else 1

        gate = SchemaGate(read_version, needs=2, recheck=recheck, clock=lambda: float(number))
        for number, partition in enumerate(traffic.requests):  # noqa: B007 - the closures read it
            try:
                gate.check(partition)
            except SchemaTooOld:
                result.refused += 1
                continue
            run_steps(_steps([], migrated=True))
            result.served[partition] += 1
        return result

    return run


def _same(reference: Result, other: Result) -> bool:
    """All partitions are served, and at most a few requests less after each migration."""
    lost = reference.served.total() - other.served.total()
    return reference.served.keys() == other.served.keys() and 0 <= lost <= other.refused


SUITE = Suite(
    technique="reliability.compatible_rollout",
    variants=(
        Variant("fail late", fail_late),
        Variant("ask every time while old", _gated(0)),
        Variant("ask again at an interval", _gated(50)),
    ),
    datasets={
        "small": lambda: make(20, 1_000),
        "medium": lambda: make(100, 5_000),
        "large": lambda: make(400, 25_000),
    },
    equivalent=_same,
    observe=lambda result: {
        "served": result.served.total(),
        "half_done": result.half_done,
        "version_reads": result.version_reads,
    },
    time_is_secondary=True,
    notes="a gate that waits before it asks again serves a migrated partition a little later",
)
