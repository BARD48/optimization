"""Documents that need one essential step and several slow ones: when can each of them be read?"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.reliability.usable_first.baseline import Pipeline
from velopt.reliability.usable_first.optimized import StagedItem, StagedItems, run_stages

NAMES = ("summary", "keywords", "preview")


@dataclass(frozen=True)
class Work:
    documents: list[str]
    rounds: int


@dataclass
class Outcome:
    items: dict[str, Any] = field(default_factory=dict)
    steps: int = 0
    readable_after: list[int] = field(default_factory=list)


def _digest(value: str, name: str, rounds: int, outcome: Outcome) -> str:
    """Stands for a slow step."""
    outcome.steps += 1
    return hashlib.pbkdf2_hmac("sha256", value.encode(), name.encode(), rounds).hex()


def _pipeline(work: Work) -> Outcome:
    outcome = Outcome()

    def step(name: str) -> Callable[[Any], Any]:
        return lambda value: _digest(value, name, work.rounds, outcome)

    pipeline = Pipeline({name: step(name) for name in NAMES})
    for number, document in enumerate(work.documents):
        essential = _digest(document, "essential", work.rounds, outcome)
        pipeline.add(str(number), essential)
        outcome.readable_after.append(outcome.steps)
    outcome.items = pipeline.items
    return outcome


def _staged(work: Work) -> Outcome:
    outcome = Outcome()

    def step(name: str) -> Callable[[StagedItem], Any]:
        return lambda item: _digest(item.value, name, work.rounds, outcome)

    with StagedItems() as items:
        for number, document in enumerate(work.documents):
            essential = _digest(document, "essential", work.rounds, outcome)
            items.publish(str(number), essential, NAMES)
            outcome.readable_after.append(outcome.steps)
        run_stages(items, {name: step(name) for name in NAMES})
        for number in range(len(work.documents)):
            item = items.get(str(number))
            assert item is not None and item.complete
            outcome.items[item.key] = (item.value, item.extras)
    return outcome


def _work(documents: int, rounds: int) -> Work:
    return Work([text(80, seed) for seed in range(documents)], rounds)


SUITE = Suite(
    technique="reliability.usable_first",
    variants=(Variant("one pipeline", _pipeline), Variant("usable first", _staged)),
    datasets={
        "small": lambda: _work(5, 500),
        "medium": lambda: _work(40, 1_000),
        "large": lambda: _work(200, 1_500),
    },
    equivalent=lambda expected, result: expected.items == result.items,
    observe=lambda outcome: {
        "steps": outcome.steps,
        "mean_steps_until_readable": sum(outcome.readable_after) / len(outcome.readable_after),
    },
    time_is_secondary=True,
    notes="both do the same steps; what differs is after how many of them an item can be read",
)
