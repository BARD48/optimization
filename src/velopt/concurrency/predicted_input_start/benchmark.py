"""Requests whose input looks complete some time before it is known to be, in virtual time."""

from __future__ import annotations

import asyncio
import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.predicted_input_start import baseline, optimized

WORK_SECONDS = 1.0
CONFIRM_AFTER = 0.6
Turn = tuple[str, str]


@dataclass(frozen=True)
class Outcome:
    answers: list[str]
    waits: list[float]
    runs: int


def _turns(number: int) -> list[Turn]:
    """The probable and the final text. One time in eight something is still added."""
    pick = random.Random(number)
    return [
        (f"question {n}", f"question {n}" + (" and more" if pick.random() < 0.125 else ""))
        for n in range(number)
    ]


def _run(make: Callable[..., object]) -> Callable[[list[Turn]], Outcome]:
    def run(turns: list[Turn]) -> Outcome:
        async def main() -> Outcome:
            loop = asyncio.get_running_loop()
            runs = 0

            async def work(text: str) -> str:
                nonlocal runs
                runs += 1
                await asyncio.sleep(WORK_SECONDS)
                return hashlib.sha256(text.encode()).hexdigest()

            starter = make(work)
            answers, waits = [], []
            for probable, final in turns:
                starter.propose(probable)  # type: ignore[attr-defined]
                await asyncio.sleep(CONFIRM_AFTER)
                begin = loop.time()
                answers.append((await starter.confirm(final)).value)  # type: ignore[attr-defined]
                waits.append(loop.time() - begin)
            await starter.discard()  # type: ignore[attr-defined]
            return Outcome(answers, waits, runs)

        return run_virtual(main())

    return run


SUITE = Suite(
    technique="concurrency.predicted_input_start",
    variants=(
        Variant("wait, then start", _run(baseline.WaitThenStart)),
        Variant("start on the guess", _run(optimized.PredictedStart)),
    ),
    datasets={
        "small": lambda: _turns(50),
        "medium": lambda: _turns(500),
        "large": lambda: _turns(3000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "mean_wait_s": sum(outcome.waits) / len(outcome.waits),
        "runs": outcome.runs,
    },
    time_is_secondary=True,
    notes="virtual seconds waited after the input is confirmed, and runs of the work paid for",
)
