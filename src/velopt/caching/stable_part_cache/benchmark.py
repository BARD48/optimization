"""A report: which columns to show is slow to decide, the rows change all the time."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.stable_part_cache import baseline, optimized

TTL = 30.0
#: the report asked for, and whether a row is added first
Requests = list[tuple[str, bool]]
Decide = Callable[[str], tuple[str, ...]]
Fresh = Callable[[str], tuple[int, ...]]
Join = Callable[[tuple[str, ...], tuple[int, ...]], tuple[Any, ...]]
Clock = Callable[[], float]


@dataclass(frozen=True)
class Outcome:
    answers: list[tuple]
    truth: list[tuple]
    decisions: int


def _requests(number: int) -> Requests:
    pick = random.Random(number)
    return [(f"report-{pick.randrange(20)}", pick.random() < 0.2) for _ in range(number)]


def _run(make: Callable[..., object]) -> Callable[[Requests], Outcome]:
    def run(requests: Requests) -> Outcome:
        rows: dict[str, list[int]] = {}
        decisions = 0
        now = 0.0

        def decide(report: str) -> tuple[str, ...]:
            nonlocal decisions
            decisions += 1
            key = hashlib.pbkdf2_hmac("sha256", report.encode(), b"columns", 200)
            return ("name", f"column-{key[0] % 5}")

        def fresh(report: str) -> tuple[int, ...]:
            return tuple(rows.get(report, ()))

        def join(columns: tuple[str, ...], values: tuple[int, ...]) -> tuple:
            return columns, values[-10:]

        cache = make(decide, fresh, join, lambda: now)
        answers, truth = [], []
        for report, adds in requests:
            now += 1.0
            if adds:
                rows.setdefault(report, []).append(int(now))
            answer = cache.get(report, report)  # type: ignore[attr-defined]
            answers.append(answer.value if isinstance(answer, optimized.Joined) else answer)
            truth.append(fresh(report)[-10:])
        return Outcome(answers, truth, decisions)

    return run


def _whole(decide: Decide, fresh: Fresh, join: Join, clock: Clock) -> object:
    return baseline.WholeResultCache(decide, fresh, join, ttl=TTL, clock=clock)


def _stable(decide: Decide, fresh: Fresh, join: Join, clock: Clock) -> object:
    return optimized.StablePartCache(decide, fresh, join, ttl=600.0, clock=clock)


def _current(expected: Outcome, result: Outcome) -> bool:
    """Every answer of the second carries the rows as they are now."""
    return [rows for _, rows in result.answers] == result.truth == expected.truth


SUITE = Suite(
    technique="caching.stable_part_cache",
    variants=(
        Variant("whole result, 30 s", _run(_whole)),
        Variant("decision only", _run(_stable)),
    ),
    datasets={
        "small": lambda: _requests(200),
        "medium": lambda: _requests(1500),
        "large": lambda: _requests(6000),
    },
    equivalent=_current,
    observe=lambda outcome: {
        "old_answers": sum(
            rows != true for (_, rows), true in zip(outcome.answers, outcome.truth, strict=True)
        )
        / len(outcome.answers),
        "decisions": outcome.decisions,
    },
    time_is_secondary=True,
    notes="one second between requests, simulated; the decision is a few hundred hash rounds",
)
