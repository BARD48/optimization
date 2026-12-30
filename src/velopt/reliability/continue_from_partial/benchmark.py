"""A producer whose every word costs work and which is cut off a few times per output."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.reliability.continue_from_partial.baseline import start_over
from velopt.reliability.continue_from_partial.optimized import (
    ContinuedOutput,
    OutputPart,
    continue_output,
)


@dataclass(frozen=True)
class Task:
    words: list[str]
    cuts: list[float]  # how far each interrupted call gets, as a share of what it has to write


class _Producer:
    """Writes the task's words. A continuation repeats the last eight words, as producers do."""

    def __init__(self, task: Task) -> None:
        self._words, self._cuts = task.words, list(task.cuts)

    def __call__(self, beginning: str) -> OutputPart:
        start = max(0, len(beginning.split(" ")) - 1 - 8) if beginning else 0
        left = self._words[start:]
        finished = not self._cuts
        if not finished:
            left = left[: max(12, int(len(left) * self._cuts.pop(0)))]
        for word in left:
            hashlib.pbkdf2_hmac("sha256", word.encode(), b"cost", 20)
        return OutputPart(
            "".join(word + " " for word in left), finished, {"words_produced": len(left)}
        )


def _over(tasks: list[Task]) -> list[ContinuedOutput]:
    return [start_over(_Producer(task)) for task in tasks]


def _continued(tasks: list[Task]) -> list[ContinuedOutput]:
    return [continue_output(_Producer(task), can_continue=True) for task in tasks]


def _tasks(count: int, length: int) -> Callable[[], list[Task]]:
    def make() -> list[Task]:
        pick = random.Random(count)
        return [
            Task(words(length, seed), [pick.uniform(0.3, 0.9) for _ in range(seed % 4)])
            for seed in range(count)
        ]

    return make


SUITE = Suite(
    technique="reliability.continue_from_partial",
    variants=(Variant("start over", _over), Variant("continue", _continued)),
    datasets={"small": _tasks(4, 60), "medium": _tasks(12, 120), "large": _tasks(16, 250)},
    equivalent=lambda expected, result: (
        [(output.text, output.complete) for output in expected]
        == [(output.text, output.complete) for output in result]
    ),
    observe=lambda outputs: {
        "calls": sum(output.parts for output in outputs),
        "words_produced": sum(output.usage["words_produced"] for output in outputs),
    },
    notes="each word costs a fixed amount of work; both variants meet the same interruptions",
)
