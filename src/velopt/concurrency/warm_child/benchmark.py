"""Small jobs in a new process each, and in one process that is kept."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.concurrency.warm_child import baseline, optimized
from velopt.concurrency.warm_child.optimized import Reply

FUNCTION = "velopt.concurrency.warm_child.jobs:word_counts"


def _run(make: Callable[[str], Any]) -> Callable[[list[bytes]], list[Reply]]:
    def run(texts: list[bytes]) -> list[Reply]:
        with make(FUNCTION) as worker:
            return [worker.call({"top": 5}, one) for one in texts]

    return run


def _texts(count: int) -> list[bytes]:
    return [text(400, seed).encode() for seed in range(count)]


SUITE = Suite(
    technique="concurrency.warm_child",
    variants=(
        Variant("a process per job", _run(baseline.ProcessPerJob)),
        Variant("a warm child", _run(optimized.WarmWorker)),
    ),
    datasets={"small": lambda: _texts(2), "medium": lambda: _texts(5), "large": lambda: _texts(8)},
    notes="the start and the end of the warm child are part of its time",
)
