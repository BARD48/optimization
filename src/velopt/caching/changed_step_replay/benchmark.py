"""A pipeline over texts that is run after each of several small changes."""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.caching.changed_step_replay import Step, StepRunner
from velopt.caching.changed_step_replay.baseline import RunAll


@dataclass(frozen=True)
class Outcome:
    outputs: list[dict[str, Any]]
    executed: int


def _split(documents: list[str]) -> list[list[str]]:
    return [document.lower().replace(".", "").split() for document in documents]


def _count(words: list[list[str]]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for document in words:
        counts.update(document)
    return dict(sorted(counts.items()))


def _digest(words: list[list[str]]) -> list[str]:
    return [
        hashlib.pbkdf2_hmac("sha256", " ".join(document).encode(), b"", 20).hex()
        for document in words
    ]


def _top(size: int) -> Callable[[dict[str, int]], list[str]]:
    return lambda counts: sorted(counts, key=lambda word: (-counts[word], word))[:size]


def _report(top: list[str], digests: list[str], title: str) -> str:
    return f"{title}: {', '.join(top)}; {len(set(digests))} documents"


def pipeline(top: int = 5) -> list[Step]:
    return [
        Step("words", _split, ("documents",)),
        Step("counts", _count, ("words",)),
        Step("digests", _digest, ("words",)),
        Step("top", _top(top), ("counts",), version=f"top {top}"),
        Step("report", _report, ("top", "digests", "title")),
    ]


def _with(make: Callable[[], Any]) -> Callable[[list[str]], Outcome]:
    def run(documents: list[str]) -> Outcome:
        runner = make()
        changed = [*documents[:-1], documents[-1] + " something new"]
        runs = [
            runner.run(pipeline(), {"documents": documents, "title": "first"}),
            runner.run(pipeline(), {"documents": documents, "title": "another title"}),
            runner.run(pipeline(8), {"documents": documents, "title": "another title"}),
            runner.run(pipeline(8), {"documents": changed, "title": "another title"}),
            runner.run(pipeline(3), {"documents": changed, "title": "another title"}),
        ]
        return Outcome([one.outputs for one in runs], sum(len(one.executed) for one in runs))

    return run


SUITE = Suite(
    technique="caching.changed_step_replay",
    variants=(
        Variant("run all", _with(RunAll)),
        Variant("changed steps", _with(StepRunner)),
    ),
    datasets={
        "small": lambda: [text(100, seed=number) for number in range(20)],
        "medium": lambda: [text(200, seed=number) for number in range(100)],
        "large": lambda: [text(300, seed=number) for number in range(300)],
    },
    equivalent=lambda expected, result: expected.outputs == result.outputs,
    observe=lambda r: {"steps_executed": r.executed},
    notes="five runs: the first, another title, another setting, one changed document, another "
    "setting",
)
