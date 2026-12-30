"""Load nested records, hold them, and read some of them back."""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.memory._held import held_bytes
from velopt.memory.compact_records import baseline, optimized


@dataclass(frozen=True)
class Load:
    lines: list[str]
    reads: list[int]


def _load(count: int) -> Load:
    pick = random.Random(count)
    lines = [
        json.dumps(
            {
                "id": row["id"],
                "owner": {"name": row["name"], "group": row["group"], "active": row["active"]},
                "tags": row["note"].split()[:4],
                "score": row["score"],
                "parent": None,
            }
        )
        for row in records(count)
    ]
    return Load(lines, [pick.randrange(count) for _ in range(count // 10)])


def _hold(build: Callable[[Iterable[Any]], Sequence[Any]]) -> Callable[[Load], Any]:
    def run(load: Load) -> tuple[Sequence[Any], list[Any]]:
        held = build(json.loads(line) for line in load.lines)
        return held, [held[at]["owner"]["name"] for at in load.reads]

    return run


def _same(expected: Any, result: Any) -> bool:
    return expected[1] == result[1] and list(expected[0]) == list(result[0])


SUITE = Suite(
    technique="memory.compact_records",
    variants=(
        Variant("list of dicts", _hold(baseline.plain_records)),
        Variant("encoded", _hold(optimized.CompactRecords)),
    ),
    datasets={
        "small": lambda: _load(1000),
        "medium": lambda: _load(10_000),
        "large": lambda: _load(40_000),
    },
    equivalent=_same,
    observe=lambda result: {"held_bytes": held_bytes(result[0])},
    time_is_secondary=True,
    notes="held_bytes is what stays in memory; one record in ten is read once",
)
