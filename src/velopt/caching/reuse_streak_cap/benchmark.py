"""A list of facts that grows by one; updating it from its last version loses one now and then."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.reuse_streak_cap import baseline, optimized

#: the facts known at each step, and which steps lose one
History = tuple[list[str], frozenset[int]]


@dataclass(frozen=True)
class Outcome:
    missing: list[int]
    full_runs: int


def _history(steps: int) -> History:
    pick = random.Random(steps)
    return [f"fact {n}" for n in range(steps)], frozenset(
        n for n in range(steps) if pick.random() < 0.15
    )


def _write(fact: str) -> str:
    """The work that each fact costs when it is written from the source."""
    return f"{fact}: {hashlib.sha256(fact.encode() * 50).hexdigest()[:8]}"


def _run(make: Callable[..., Any]) -> Callable[[History], Outcome]:
    def run(history: History) -> Outcome:
        facts, lossy = history

        def full(count: int) -> tuple[str, ...]:
            return tuple(_write(fact) for fact in facts[:count])

        def derive(previous: tuple[str, ...], count: int) -> tuple[str, ...] | None:
            kept = previous[1:] if count - 1 in lossy else previous
            value = (*kept, _write(facts[count - 1]))
            # The check looks at one step: no shorter than before.
            return value if len(value) >= len(previous) else None

        chain = make(full, derive)
        missing, full_runs = [], 0
        for count in range(1, len(facts) + 1):
            answer = chain.get("summary", count)
            full_runs += answer.full_run
            missing.append(count - len(answer.value))
        return Outcome(missing, full_runs)

    return run


SUITE = Suite(
    technique="caching.reuse_streak_cap",
    variants=(
        Variant("reuse while the check passes", _run(baseline.AlwaysReuse)),
        Variant(
            "full after 8 reuses",
            _run(lambda full, derive: optimized.ReuseChain(full, derive, max_reuses=8)),
        ),
    ),
    datasets={
        "small": lambda: _history(100),
        "medium": lambda: _history(400),
        "large": lambda: _history(1500),
    },
    equivalent=lambda expected, result: all(
        ours <= theirs for theirs, ours in zip(expected.missing, result.missing, strict=True)
    ),
    observe=lambda outcome: {
        "mean_missing": sum(outcome.missing) / len(outcome.missing),
        "full_runs": outcome.full_runs,
    },
    time_is_secondary=True,
    notes="the full runs are the price of keeping the loss small",
)
