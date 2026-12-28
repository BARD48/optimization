"""Documents to parse, a few of them damaged: how far does each sweep get?"""

from __future__ import annotations

import contextlib
import json
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.reliability.item_isolation import baseline
from velopt.reliability.item_isolation.optimized import SweepReport, sweep


@dataclass
class Swept:
    items: int
    finished: list[str] = field(default_factory=list)


def documents(count: int, damaged: int) -> list[str]:
    texts = [json.dumps(record) for record in records(count)]
    for index in random.Random(count).sample(range(count // 3, count), damaged):
        texts[index] = texts[index][:-20]
    return texts


def _run(
    walk: Callable[[list[str], Callable[[str], Any]], SweepReport],
) -> Callable[[list[str]], Swept]:
    def run(texts: list[str]) -> Swept:
        swept = Swept(len(texts))

        def work(text: str) -> None:
            swept.finished.append(json.loads(text)["name"])

        with contextlib.suppress(ValueError):  # the plain loop ends with the first one
            walk(texts, work)
        return swept

    return run


def _nothing_lost(expected: Swept, result: Swept) -> bool:
    """Everything the plain loop finished was finished here too, with the same outcome."""
    return result.finished[: len(expected.finished)] == expected.finished


SUITE = Suite(
    technique="reliability.item_isolation",
    variants=(
        Variant("plain loop", _run(baseline.sweep)),
        Variant("guard each item", _run(sweep)),
    ),
    datasets={
        "small": lambda: documents(1_000, 5),
        "medium": lambda: documents(10_000, 50),
        "large": lambda: documents(40_000, 200),
    },
    equivalent=_nothing_lost,
    observe=lambda swept: {
        "finished": len(swept.finished),
        "untouched_or_failed": swept.items - len(swept.finished),
    },
    time_is_secondary=True,
    notes="the plain loop is quicker because it stops at the first damaged document",
)
