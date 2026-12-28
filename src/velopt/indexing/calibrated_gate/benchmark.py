"""Inputs with a few cheap scores each; for most of them the expensive stage finds nothing."""

from __future__ import annotations

import random
from collections.abc import Callable
from hashlib import blake2b
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.indexing.calibrated_gate.baseline import NoGate
from velopt.indexing.calibrated_gate.optimized import Gate, choose_threshold

MISS_RATE = 0.05


class Input(NamedTuple):
    scores: list[float]
    useful: bool
    content: bytes


class Work(NamedTuple):
    past: list[Input]  # the examples
    new: list[Input]


class Outcome(NamedTuple):
    results: list[str]
    runs: int
    missed: int


def make(count: int, seed: int = 1) -> Work:
    """Three inputs in ten are useful. Their best score is higher on average, with an overlap."""
    pick = random.Random(seed)

    def one() -> Input:
        useful = pick.random() < 0.3
        best = pick.betavariate(6, 3) if useful else pick.betavariate(2, 5)
        scores = [best, *(best * pick.random() for _ in range(4))]
        pick.shuffle(scores)
        return Input(scores, useful, pick.randbytes(2_000))

    return Work([one() for _ in range(1_000)], [one() for _ in range(count)])


def expensive(given: Input) -> str:
    """Stands for a large model: slow, and it returns something for useful inputs only."""
    digest = blake2b(digest_size=8)
    for _ in range(30):
        digest.update(given.content)
    return digest.hexdigest() if given.useful else ""


def _with(create: Callable[[Work], Any]) -> dict[str, Callable[..., Any]]:
    """The threshold is chosen in the set-up, as it would be long before."""

    def run(prepared: tuple[Any, list[Input]]) -> Outcome:
        gate, inputs = prepared
        runs = 0

        def stage(given: Input) -> str:
            nonlocal runs
            runs += 1
            return expensive(given)

        results = [gate.run(given.scores, lambda given=given: stage(given), "") for given in inputs]
        missed = sum(
            given.useful and not result for given, result in zip(inputs, results, strict=True)
        )
        return Outcome(results, runs, missed)

    return {"run": run, "setup": lambda work: (create(work), work.new)}


def _calibrated(work: Work) -> Gate:
    examples = [(max(given.scores), given.useful) for given in work.past]
    return Gate(choose_threshold(examples, miss_rate=MISS_RATE))


def same_but_for_misses(expected: Outcome, result: Outcome) -> bool:
    """A result is the same or missing, and few are missing: twice the promised rate and ten."""
    useful = sum(map(bool, expected.results))
    return result.missed <= 2 * MISS_RATE * useful + 10 and all(
        found in (full, "") for full, found in zip(expected.results, result.results, strict=True)
    )


SUITE = Suite(
    technique="indexing.calibrated_gate",
    variants=(
        Variant("always", **_with(lambda work: NoGate())),
        Variant("calibrated gate", **_with(_calibrated)),
    ),
    datasets={
        "small": lambda: make(80),
        "medium": lambda: make(2_000),
        "large": lambda: make(5_000),
    },
    equivalent=same_but_for_misses,
    observe=lambda outcome: {"stage_runs": outcome.runs, "useful_missed": outcome.missed},
    notes="the gate may miss one useful input in twenty; look at useful_missed as well as the time",
)
