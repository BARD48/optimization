"""Feed a stream of events, asking for the newest of a key now and then."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.memory.newest_n import baseline, optimized

LIMIT = 20
Event = tuple[int, int, int]


def _events(count: int) -> list[Event]:
    """Fifty keys; times rise, but an event can be a little late."""
    pick = random.Random(count)
    return [(pick.randrange(50), n, n - pick.randrange(100)) for n in range(count)]


def _use(make: Callable[[int], Any]) -> Callable[[list[Event]], dict[str, Any]]:
    def run(events: list[Event]) -> dict[str, Any]:
        held, answers = make(LIMIT), []
        for number, (key, item, at) in enumerate(events):
            held.add(key, item, at)
            if number % 500 == 0:
                answers.append(held.newest(key))
        answers += [held.newest(key) for key in range(50)]
        return {"answers": answers, "held": len(held)}

    return run


SUITE = Suite(
    technique="memory.newest_n",
    variants=(
        Variant("keep all", _use(baseline.KeepAll)),
        Variant("newest only", _use(optimized.NewestN)),
    ),
    datasets={
        "small": lambda: _events(10_000),
        "medium": lambda: _events(50_000),
        "large": lambda: _events(150_000),
    },
    equivalent=lambda expected, result: expected["answers"] == result["answers"],
    observe=lambda result: {"items_held": result["held"]},
    time_is_secondary=True,
    notes="items_held is counted at the end; without a bound it grows with the stream",
)
