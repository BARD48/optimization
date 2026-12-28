"""Queue requests, then let a worker read three of their fields."""

from __future__ import annotations

import random
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.memory._held import held_bytes
from velopt.memory.thin_work_items import baseline, optimized


@dataclass(frozen=True)
class Load:
    requests: int
    body_bytes: int


def _requests(load: Load) -> Iterator[dict[str, Any]]:
    pick = random.Random(load.requests)
    for number in range(load.requests):
        yield {
            "id": f"request-{number}",
            "priority": pick.randrange(5),
            "query": f"find {pick.randrange(10**6)}",
            "headers": {f"x-header-{n}": f"{number}-{n}" for n in range(12)},
            "body": bytes(load.body_bytes),
        }


def _work(item: Any) -> tuple[str, int]:
    return f"{item['id']} {item['query']}", item["priority"] * 2


def _whole(load: Load) -> tuple[Any, list[Any]]:
    queue = baseline.whole(_requests(load))
    return queue, [(position, *_work(item)) for position, item in queue]


def _thin(load: Load) -> tuple[Any, list[Any]]:
    queue = optimized.thin(_requests(load), ("id", "priority", "query"))
    return queue, [(item.position, *_work(item)) for item in queue]


SUITE = Suite(
    technique="memory.thin_work_items",
    variants=(Variant("whole requests", _whole), Variant("three fields", _thin)),
    datasets={
        "small": lambda: Load(200, 10_000),
        "medium": lambda: Load(2000, 20_000),
        "large": lambda: Load(8000, 20_000),
    },
    equivalent=lambda expected, result: expected[1] == result[1],
    observe=lambda result: {"queue_bytes": held_bytes(result[0])},
    time_is_secondary=True,
    notes="queue_bytes is what a full queue keeps alive",
)
