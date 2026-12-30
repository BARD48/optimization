"""Callers with little patience who ask for reports that take longer than that."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.caching.late_result_kept import LateResults
from velopt.caching.late_result_kept.baseline import CancelOnTimeout

PATIENCE = 0.5
STEP_SECONDS = 0.1


def _steps(name: str) -> int:
    """One report of five is ready in time, the others take twice the patience of the caller."""
    return 3 if name.startswith("report 0") else 10


@dataclass(frozen=True)
class Outcome:
    answers: list[str | None]
    started: int
    finished: int


def _with(make: Callable[[Callable[[], float]], Any]) -> Callable[[int], Outcome]:
    async def serve(rounds: int) -> Outcome:
        started, finished = 0, 0
        loop = asyncio.get_running_loop()

        async def report(name: str) -> str:
            nonlocal started, finished
            started += 1
            digest = name.encode()
            for _ in range(_steps(name)):
                await asyncio.sleep(STEP_SECONDS)
                digest = hashlib.sha256(digest * 64).digest()
            finished += 1
            return digest.hex()

        results = make(loop.time)

        async def caller(number: int) -> str | None:
            name = f"report {number % 5} of week {number // 50}"
            answer: str | None = await results.get(
                name, lambda: report(name), scope="team", patience=PATIENCE, fallback=None
            )
            return answer

        answers: list[str | None] = []
        for start in range(0, rounds * 10, 10):  # ten callers, then half a second of pause
            answers += await asyncio.gather(*(caller(start + n) for n in range(10)))
            await asyncio.sleep(0.5)
        await results.aclose()
        return Outcome(answers, started, finished)

    def run(rounds: int) -> Outcome:
        return run_virtual(serve(rounds))

    return run


def no_wrong_answer(expected: Outcome, result: Outcome) -> bool:
    """Same questions, right answers: a report has one possible text, a fallback is ``None``.

    Whoever got a report from the reference must get the same one here.
    """

    def right(answer: str | None, number: int) -> bool:
        name = f"report {number % 5} of week {number // 50}"
        digest = name.encode()
        for _ in range(_steps(name)):
            digest = hashlib.sha256(digest * 64).digest()
        return answer is None or answer == digest.hex()

    return (
        len(expected.answers) == len(result.answers)
        and all(right(answer, number) for number, answer in enumerate(result.answers))
        and all(
            usual is None or usual == late
            for usual, late in zip(expected.answers, result.answers, strict=True)
        )
    )


SUITE = Suite(
    technique="caching.late_result_kept",
    variants=(
        Variant("cancel on timeout", _with(lambda clock: CancelOnTimeout())),
        Variant(
            "finish and keep",
            _with(lambda clock: LateResults(work_limit=5, keep_for=600, clock=clock)),
        ),
    ),
    datasets={"small": lambda: 10, "medium": lambda: 50, "large": lambda: 200},
    equivalent=no_wrong_answer,
    observe=lambda r: {
        "answered_share": sum(answer is not None for answer in r.answers) / len(r.answers),
        "works_started": r.started,
        "works_finished": r.finished,
    },
    time_is_secondary=True,
    notes="most reports take one second and a caller waits for half a second; waiting is "
    "simulated and takes no real time, so the wall time is the bookkeeping and the work itself",
)
