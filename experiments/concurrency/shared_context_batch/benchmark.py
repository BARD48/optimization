"""Questions about one long text, sent to a service that sometimes mixes up a group."""

from __future__ import annotations

import asyncio
import json
import random
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from functools import partial
from hashlib import sha256

from experiments.concurrency.shared_context_batch import baseline, optimized
from experiments.concurrency.shared_context_batch.optimized import Ask, Reply
from velopt.bench import Suite, Variant
from velopt.bench.data import text, words
from velopt.bench.virtual_time import run_virtual

Questions = tuple[str, list[str]]


@dataclass(frozen=True)
class Outcome:
    answers: list[str | None]
    calls: int
    bytes_sent: int
    asked: int
    seconds: float


def _questions(count: int) -> Questions:
    return text(1500), [f"What about {word} ({n})?" for n, word in enumerate(words(count))]


def _ask_all(
    way: Callable[[str, list[str], Ask], Awaitable[list[Reply]]],
) -> Callable[[Questions], Outcome]:
    async def work(context: str, questions: list[str]) -> Outcome:
        pick = random.Random(len(questions))
        calls = sent = asked = 0

        async def service(context: str, numbered: Mapping[str, str]) -> list[tuple[str, str]]:
            nonlocal calls, sent, asked
            message = json.dumps({"context": context, "questions": numbered}).encode()
            calls, sent, asked = calls + 1, sent + len(message), asked + len(numbered)
            # Reading takes time for each byte, answering for each question.
            await asyncio.sleep(0.05 + len(message) / 1e5 + 0.05 * len(numbered))
            pairs = [
                (name, sha256((context + question).encode()).hexdigest()[:12])
                for name, question in numbered.items()
            ]
            if len(pairs) > 1:
                pick.shuffle(pairs)
                kind = pick.random()
                if kind < 0.1:
                    pairs.pop()
                elif kind < 0.2:
                    pairs.append((pairs[0][0], "another answer"))
                elif kind < 0.25:
                    raise ConnectionError("cut off")
            return pairs

        loop = asyncio.get_running_loop()
        began = loop.time()
        replies = await way(context, questions, service)
        answers = [reply.answer for reply in replies]
        return Outcome(answers, calls, sent, asked, loop.time() - began)

    return lambda questions: run_virtual(work(*questions))


SUITE = Suite(
    technique="concurrency.shared_context_batch",
    variants=(
        Variant("one by one", _ask_all(baseline.ask_each)),
        Variant("groups of 5", _ask_all(partial(optimized.ask_together, group=5))),
        Variant("groups of 20", _ask_all(partial(optimized.ask_together, group=20))),
    ),
    datasets={
        "small": lambda: _questions(40),
        "medium": lambda: _questions(300),
        "large": lambda: _questions(1500),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "calls": outcome.calls,
        "bytes_sent": outcome.bytes_sent,
        "questions_sent": outcome.asked,
        "simulated_s": outcome.seconds,
    },
    time_is_secondary=True,
    notes="the simulated service answers each question for itself; a real one may let the "
    "questions of a group influence each other",
)
