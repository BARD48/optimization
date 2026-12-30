"""Texts from a deterministic producer: how often it runs, and how many tokens it reads, writes."""

from __future__ import annotations

import asyncio
import random
import re
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import aclosing
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.io.inline_operations import baseline, optimized

#: Tokens of the request that every run reads again.
PROMPT = 200


@dataclass(frozen=True)
class Script:
    """``words[0]``, then ``expressions[0]``, then ``words[1]`` and so on."""

    words: tuple[str, ...]
    expressions: tuple[str, ...]


@dataclass(frozen=True)
class Outcome:
    texts: list[str]
    runs: int
    read: int
    written: int


class _Producer:
    """One token for each word or marker. Counts what it reads and writes."""

    def __init__(self, script: Script) -> None:
        self.script = script
        self.runs = self.read = self.written = 0

    async def write(
        self, start: int, values: Sequence[str] | None, read: int
    ) -> AsyncIterator[str]:
        self.runs += 1
        self.read += PROMPT + read
        script = self.script
        if start:
            yield " "  # a continuation goes on behind the value
        for number in range(start, len(script.words)):
            for word in script.words[number].split(" "):
                if word:
                    self.written += 1
                    yield word + " "
            if number < len(script.expressions):
                self.written += 1
                if values is None:
                    yield "{{=" + script.expressions[number] + "}}"
                else:
                    yield values[number]
                yield " "


def _scripts(count: int, sums: int, seed: int = 1) -> list[Script]:
    pick = random.Random(seed)

    def words() -> str:
        return " ".join(pick.choice(("the", "total", "of", "it", "is")) for _ in range(12))

    return [
        Script(
            tuple(words() for _ in range(sums + 1)),
            tuple(f"{pick.randint(2, 99)}*{pick.randint(2, 99)}" for _ in range(sums)),
        )
        for _ in range(count)
    ]


async def _tool_step(producer: _Producer) -> str:
    result = await baseline.with_tool_step(
        lambda: producer.write(0, None, 0),
        lambda text: re.findall(r"\{\{=(.*?)\}\}", text),
        lambda values: producer.write(0, values, len(values)),
        optimized.arithmetic,
    )
    return result.text


def _relay(continue_after: bool) -> Callable[[_Producer], object]:
    async def run(producer: _Producer) -> str:
        relay = optimized.InlineOperations(continuations=16)

        def resume(text: str, results: tuple[optimized.Computed, ...]) -> AsyncIterator[str]:
            return producer.write(len(results), None, len(text.split()))

        parts = []
        source = relay.stream(
            lambda: producer.write(0, None, 0), resume if continue_after else None
        )
        async with aclosing(source) as stream:
            async for piece in stream:
                parts.append(piece)
        return "".join(parts)

    return run


def _run(way: Callable[[_Producer], object]) -> Callable[[list[Script]], Outcome]:
    async def main(scripts: list[Script]) -> Outcome:
        texts, runs, read, written = [], 0, 0, 0
        for script in scripts:
            producer = _Producer(script)
            text = await way(producer)  # type: ignore[misc]
            texts.append(" ".join(text.split()))
            runs += producer.runs
            read += producer.read
            written += producer.written
        return Outcome(texts, runs, read, written)

    return lambda scripts: asyncio.run(main(scripts))


SUITE = Suite(
    technique="io.inline_operations",
    variants=(
        Variant("tool step", _run(_tool_step)),
        Variant("values put in", _run(_relay(False))),
        Variant("put in and continued", _run(_relay(True))),
    ),
    datasets={
        "small": lambda: _scripts(5, 1),
        "medium": lambda: _scripts(20, 2),
        "large": lambda: _scripts(50, 4),
        "nothing to compute": lambda: _scripts(20, 0),
    },
    equivalent=lambda expected, result: expected.texts == result.texts,
    observe=lambda outcome: {
        "producer_runs": outcome.runs,
        "tokens_read": outcome.read,
        "tokens_written": outcome.written,
    },
    time_is_secondary=True,
    notes="runs and tokens; continuing costs one run for each value, more than a tool step",
)
