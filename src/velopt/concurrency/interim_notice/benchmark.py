"""Answers that take a while and answers that come at once, in virtual time."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.interim_notice import baseline, optimized

WRITE_SECONDS = 0.8
FIXED = ("One moment.", "Still working on it.")


@dataclass(frozen=True)
class Outcome:
    output: list[str]
    longest_silence: float
    silence: float
    notices: int
    writer_calls: int
    seconds: float


def _answers(number: int, slow_share: float = 0.5) -> list[tuple[float, ...]]:
    """For each answer the seconds of its steps."""
    pick = random.Random(number)
    return [
        tuple(pick.uniform(2.0, 6.0) for _ in range(pick.randint(1, 3)))
        if pick.random() < slow_share
        else (pick.uniform(0.2, 1.0),)
        for _ in range(number)
    ]


def _run(noticing: bool) -> Callable[[list[tuple[float, ...]]], Outcome]:
    async def main(answers: list[tuple[float, ...]]) -> Outcome:
        loop = asyncio.get_running_loop()
        output: list[str] = []
        silences: list[float] = []
        notices = calls = 0
        begin = loop.time()

        async def write(step: str) -> str:
            nonlocal calls
            calls += 1
            await asyncio.sleep(WRITE_SECONDS)
            return f"Now {step}."

        for number, steps in enumerate(answers):
            speaker = optimized.InterimNotices(write, fixed=FIXED)

            async def work(
                number: int = number,
                steps: tuple[float, ...] = steps,
                speaker: optimized.InterimNotices = speaker,
            ) -> AsyncIterator[str]:
                for index, seconds in enumerate(steps):
                    speaker.step(f"at step {index}")
                    await asyncio.sleep(seconds)
                yield f"answer {number}"

            stream = speaker.watch(work()) if noticing else baseline.silently(work())
            last, longest = loop.time(), 0.0
            async with aclosing(stream) as received:
                async for item in received:
                    longest, last = max(longest, loop.time() - last), loop.time()
                    if isinstance(item, optimized.Notice):
                        notices += 1
                    else:
                        output.append(item)
            silences.append(longest)
        return Outcome(
            output,
            max(silences),
            sum(silences) / len(silences),
            notices,
            calls,
            loop.time() - begin,
        )

    return lambda answers: run_virtual(main(answers))


SUITE = Suite(
    technique="concurrency.interim_notice",
    variants=(Variant("silent", _run(False)), Variant("notices", _run(True))),
    datasets={
        "small": lambda: _answers(20),
        "medium": lambda: _answers(200),
        "large": lambda: _answers(1000),
        "quick answers only": lambda: _answers(200, slow_share=0.0),
    },
    equivalent=lambda expected, result: expected.output == result.output,
    observe=lambda outcome: {
        "longest_silence_s": outcome.longest_silence,
        "mean_longest_silence_s": outcome.silence,
        "notices": outcome.notices,
        "writer_calls": outcome.writer_calls,
        "virtual_s": outcome.seconds,
    },
    time_is_secondary=True,
    notes="the time until the answer is the same; what changes is the silence before it",
)
