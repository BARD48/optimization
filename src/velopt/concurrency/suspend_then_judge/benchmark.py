"""Outputs that get a signal in the middle, some meant and some not, in virtual time."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.suspend_then_judge import baseline, optimized

ITEM_SECONDS = 0.1
ITEMS = 30
JUDGE_SECONDS = 0.6


@dataclass(frozen=True)
class Output:
    #: The signal comes after this many items.
    signal_at: int
    meant: bool


@dataclass(frozen=True)
class Outcome:
    delivered: list[int]
    unwanted: int
    lost: int
    seconds: float


def _outputs(number: int, meant_share: float = 0.5) -> list[Output]:
    pick = random.Random(number)
    return [Output(pick.randint(3, 20), pick.random() < meant_share) for _ in range(number)]


class CancelOnSignal(baseline.CancelWhenJudged[bool]):
    """The other usual way: believe the signal."""

    def signal(self, evidence: bool) -> bool:
        self.cancelled = True
        return False


async def _judge(meant: bool) -> bool:
    await asyncio.sleep(JUDGE_SECONDS)
    return meant


def _run(make: Callable[[], Any]) -> Callable[[list[Output]], Outcome]:
    async def items() -> AsyncIterator[int]:
        for number in range(ITEMS):
            await asyncio.sleep(ITEM_SECONDS)
            yield number

    async def main(outputs: list[Output]) -> Outcome:
        loop = asyncio.get_running_loop()
        delivered, unwanted, lost = [], 0, 0
        begin = loop.time()
        for output in outputs:
            control = make()
            got: list[int] = []
            async with aclosing(control.deliver(items())) as stream:
                async for item in stream:
                    got.append(item)
                    if len(got) == output.signal_at:
                        control.signal(output.meant)
            # The position of each item is its value: a gap or a repeat would show.
            if got != list(range(len(got))):
                raise AssertionError("an item was lost or repeated")
            delivered.append(len(got))
            if output.meant:
                unwanted += len(got) - output.signal_at
            else:
                lost += ITEMS - len(got)
        return Outcome(delivered, unwanted, lost, loop.time() - begin)

    return lambda outputs: run_virtual(main(outputs))


SUITE = Suite(
    technique="concurrency.suspend_then_judge",
    variants=(
        Variant("cancel when judged", _run(lambda: baseline.CancelWhenJudged(_judge))),
        Variant("cancel on the signal", _run(lambda: CancelOnSignal(_judge))),
        Variant("suspend, then judge", _run(lambda: optimized.SuspendThenJudge(_judge))),
    ),
    datasets={
        "small": lambda: _outputs(20),
        "medium": lambda: _outputs(200),
        "large": lambda: _outputs(1000),
        "hardly ever meant": lambda: _outputs(200, meant_share=0.02),
    },
    # The variants differ in where they stop, on purpose; each delivers the beginning of the
    # output in order, and that is checked while it runs.
    equivalent=lambda expected, result: len(expected.delivered) == len(result.delivered),
    observe=lambda outcome: {
        "unwanted_items": outcome.unwanted,
        "wanted_items_lost": outcome.lost,
        "virtual_s": outcome.seconds,
    },
    time_is_secondary=True,
    notes="items delivered after a meant signal, items of wanted output lost, and time in all",
)
