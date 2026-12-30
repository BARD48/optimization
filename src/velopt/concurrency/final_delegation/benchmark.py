"""Requests of which most can be answered by one step, in simulated time."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.final_delegation import baseline, optimized
from velopt.concurrency.final_delegation.optimized import Delegation, Entry, NothingFound

#: Simulated seconds: to decide what to do, and to produce one unit of text.
DECIDE, UNIT = 0.5, 0.02


@dataclass(frozen=True)
class Request:
    kind: str  # "one", "empty" (the first step finds nothing) or "two"
    length: int


@dataclass(frozen=True)
class Outcome:
    answers: list[str]
    units: int
    first_after: list[float]


def _requests(count: int, two: float, empty: float = 0.0) -> list[Request]:
    pick = random.Random(count)
    made = []
    for _ in range(count):
        draw = pick.random()
        kind = "two" if draw < two else "empty" if draw < two + empty else "one"
        made.append(Request(kind, pick.randint(50, 400)))
    return made


def _run(loop_of: Callable[..., Any]) -> Callable[[list[Request]], Outcome]:
    async def work(requests: list[Request]) -> Outcome:
        answers, firsts, units = [], [], 0
        for request in requests:

            async def produce(label: str, length: int) -> AsyncIterator[str]:
                nonlocal units
                for number in range(length):
                    await asyncio.sleep(UNIT)
                    units += 1
                    yield f"{label}{number} "

            async def step(name: str, request: Request = request) -> AsyncIterator[str]:
                if name == "first" and request.kind == "empty":
                    raise NothingFound
                async for piece in produce("", request.length):
                    yield piece

            async def decide(history: list[Entry], request: Request = request) -> Any:
                await asyncio.sleep(DECIDE)
                results = [entry.text for entry in history if entry.kind == "result"]
                if results:  # write the answer from what the steps returned
                    words = "".join(results).split()

                    async def rewrite(words: list[str] = words) -> AsyncIterator[str]:
                        nonlocal units
                        for word in words:
                            await asyncio.sleep(UNIT)
                            units += 1
                            yield f"{word} "

                    return rewrite()
                if request.kind == "two":
                    return [Delegation("first", "first"), Delegation("second", "second")]
                name = "second" if history[-1].kind == "failed" else "first"
                return [Delegation(name, name, answers_alone=True)]

            now = asyncio.get_running_loop().time
            began, first, pieces = now(), None, []
            history = [Entry("user", "question")]
            async for piece in loop_of(decide, {"first": step, "second": step}, history):
                first = first if first is not None else now() - began
                pieces.append(piece)
            answers.append("".join(pieces))
            firsts.append(first or 0.0)
        return Outcome(answers, units, firsts)

    return lambda requests: run_virtual(work(requests))


SUITE = Suite(
    technique="concurrency.final_delegation",
    variants=(
        Variant("written again", _run(baseline.coordinate_and_rewrite)),
        Variant("passed on", _run(optimized.coordinate)),
    ),
    datasets={
        "small": lambda: _requests(5, two=0.0),
        "medium": lambda: _requests(40, two=0.2, empty=0.1),
        "large": lambda: _requests(200, two=0.2, empty=0.1),
        "all_combined": lambda: _requests(40, two=1.0),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "units_produced": outcome.units,
        "mean_first_item_s": round(sum(outcome.first_after) / len(outcome.first_after), 2),
    },
    time_is_secondary=True,
    notes="seconds are simulated; the fake coordinator repeats a result word for word, a real one "
    "may rephrase it. 'all_combined' needs two steps each time, so nothing can be passed on",
)
