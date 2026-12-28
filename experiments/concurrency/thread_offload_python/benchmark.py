"""A computation in pure Python, in a loop and in threads."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

from experiments.concurrency.thread_offload_python import baseline, optimized
from velopt.bench import Suite, Variant


def collatz_steps(number: int) -> int:
    """Steps until the sequence reaches 1. Nothing in it leaves the interpreter."""
    steps = 0
    while number != 1:
        number = 3 * number + 1 if number % 2 else number // 2
        steps += 1
    return steps


@dataclass(frozen=True)
class Outcome:
    steps: list[int]
    #: Processor time divided by elapsed time: how many cores were at work on average.
    cores_used: float


def measured(mapper: Callable[..., list[int]], numbers: range) -> Outcome:
    started, used = time.perf_counter(), time.process_time()
    steps = mapper(collatz_steps, numbers)
    used = time.process_time() - used
    return Outcome(steps, used / (time.perf_counter() - started))


def _run(mapper: Callable[..., list[int]]) -> Callable[[Any], Outcome]:
    return lambda numbers: measured(mapper, numbers)


SUITE = Suite(
    technique="concurrency.thread_offload_python",
    variants=(
        Variant("loop", _run(baseline.map_in_a_loop)),
        Variant("2 threads", _run(partial(optimized.map_in_threads, workers=2))),
        Variant("4 threads", _run(partial(optimized.map_in_threads, workers=4))),
    ),
    datasets={
        "small": lambda: range(1, 2_000),
        "medium": lambda: range(1, 8_000),
        "large": lambda: range(1, 25_000),
    },
    equivalent=lambda expected, result: expected.steps == result.steps,
    observe=lambda outcome: {"cores_used": outcome.cores_used},
    notes="with an interpreter lock the threads take turns, and cores_used stays at about one or "
    "below; the clock behind it is too coarse for the small data set on some systems",
)
