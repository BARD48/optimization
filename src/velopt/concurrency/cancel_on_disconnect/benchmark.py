"""Requests of which a third are given up by their clients while they are being worked on."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.cancel_on_disconnect import baseline, optimized
from velopt.concurrency.cancel_on_disconnect.optimized import ClientChannel, ClientGone

STEPS, STEP_SECONDS, AT_ONCE = 20, 0.1, 10

Runner = Callable[[ClientChannel, Callable[[], Awaitable[int]]], Awaitable[int]]


@dataclass
class Outcome:
    #: Answers to the clients that stayed, by the number of the request.
    answers: dict[int, int] = field(default_factory=dict)
    steps: int = 0
    wasted_steps: int = 0
    seconds: float = 0.0


def _serve(run: Runner) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        loop, pick, outcome = asyncio.get_running_loop(), random.Random(count), Outcome()
        slots = asyncio.Semaphore(AT_ONCE)
        patience = [pick.uniform(0.05, 1.9) if pick.random() < 0.33 else None for _ in range(count)]

        async def request(number: int) -> None:
            async with slots:
                stays = patience[number]
                leaves_at = float("inf") if stays is None else loop.time() + stays

                async def receive() -> dict[str, Any]:
                    if stays is None:
                        await asyncio.Event().wait()
                    if (left := leaves_at - loop.time()) > 0:
                        await asyncio.sleep(left)
                    return {"type": "http.disconnect"}

                async def answer() -> int:
                    total = 0
                    for step in range(STEPS):
                        outcome.steps += 1
                        outcome.wasted_steps += loop.time() >= leaves_at
                        await asyncio.sleep(STEP_SECONDS)
                        total += number * step
                    return total

                try:
                    result = await run(ClientChannel(receive), answer)
                except ClientGone:
                    return
                if stays is None:
                    outcome.answers[number] = result

        started = loop.time()
        await asyncio.gather(*(request(number) for number in range(count)))
        outcome.seconds = loop.time() - started
        return outcome

    return lambda count: run_virtual(work(count))


SUITE = Suite(
    technique="concurrency.cancel_on_disconnect",
    variants=(
        Variant("run to the end", _serve(baseline.run_to_the_end)),
        Variant("ask every second", _serve(baseline.run_and_ask)),
        Variant("wait for the goodbye", _serve(optimized.run_while_connected)),
    ),
    datasets={"small": lambda: 40, "medium": lambda: 400, "large": lambda: 500},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "steps": outcome.steps,
        "wasted_steps": outcome.wasted_steps,
        "simulated_s": outcome.seconds,
    },
    time_is_secondary=True,
    notes="wasted steps began after their client had left; ten requests run at a time",
)
