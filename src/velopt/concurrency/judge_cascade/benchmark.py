"""Judge messages of which some are obvious, some repeated and some hard."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.judge_cascade import baseline, optimized
from velopt.concurrency.judge_cascade.optimized import StageCounts

#: What the cheap judge may get wrong. A lower agreement is not the same answer any more.
SMALLEST_AGREEMENT = 0.98


@dataclass(frozen=True)
class Message:
    number: int
    text: str
    #: What the expensive judge sees: above one half means yes.
    quality: float
    #: What the cheap judge sees: the same with an error.
    impression: float


@dataclass(frozen=True)
class Outcome:
    verdicts: list[bool]
    truth: list[bool]
    counts: StageCounts
    seconds: float

    @property
    def agreement(self) -> float:
        same = sum(a == b for a, b in zip(self.verdicts, self.truth, strict=True))
        return same / len(self.truth)


def _messages(count: int) -> list[Message]:
    pick = random.Random(count)
    made: list[Message] = []
    for number in range(count):
        if made and pick.random() < 0.3:
            made.append(pick.choice(made))
            continue
        quality = pick.betavariate(0.6, 0.6)
        impression = min(1.0, max(0.0, quality + pick.gauss(0, 0.12)))
        text = "" if pick.random() < 0.05 else f"message {number}"
        made.append(Message(number, text, quality if text else 0.0, impression))
    return made


Judge = Callable[[Message], Awaitable[Any]]


def _run(make: Callable[[Judge, Judge], Any]) -> Callable[[list[Message]], Outcome]:
    async def work(messages: list[Message]) -> Outcome:
        async def expensive(message: Message) -> bool:
            await asyncio.sleep(2.0)
            return message.quality > 0.5

        async def cheap(message: Message) -> float:
            await asyncio.sleep(0.05)
            return message.impression

        judge, now = make(expensive, cheap), asyncio.get_running_loop().time
        started = now()
        verdicts = [await judge.judge(message) for message in messages]
        truth = [message.quality > 0.5 for message in messages]
        return Outcome(verdicts, truth, judge.counts, now() - started)

    return lambda messages: run_virtual(work(messages))


def _no_text(message: Message) -> bool | None:
    return None if message.text else False


def _cascade(expensive: Judge, cheap: Judge) -> Any:
    return optimized.Cascade(
        expensive,
        cheap=cheap,
        band=(0.25, 0.75),
        rule=_no_text,
        key=lambda message: message.number,
    )


SUITE = Suite(
    technique="concurrency.judge_cascade",
    variants=(
        Variant("always expensive", _run(lambda expensive, _: baseline.AlwaysExpensive(expensive))),
        Variant("cascade", _run(_cascade)),
    ),
    datasets={
        "small": lambda: _messages(500),
        "medium": lambda: _messages(3000),
        "large": lambda: _messages(10_000),
    },
    equivalent=lambda expected, result: (
        expected.truth == result.truth and result.agreement >= SMALLEST_AGREEMENT
    ),
    observe=lambda outcome: {
        "agreement": outcome.agreement,
        "expensive_calls": outcome.counts.expensive,
        "cheap_verdicts": outcome.counts.cheap,
        "simulated_s": outcome.seconds,
    },
    time_is_secondary=True,
    notes="agreement is the share of verdicts equal to those of the expensive judge; "
    "the comparison fails below 0.98",
)
