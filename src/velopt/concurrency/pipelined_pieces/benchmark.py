"""A text that is written word by word and goes on to a slow stage, with a few corrections."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import text as made_up_text
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.pipelined_pieces import baseline, optimized
from velopt.concurrency.pipelined_pieces.optimized import Correction, Piece

Stage = Callable[[str], "asyncio.Future[str]"]
Parts = list[str | Correction]


@dataclass(frozen=True)
class Outcome:
    text: str
    result: str
    first_after: float
    done_after: float
    stage_calls: int


def _parts(words: int) -> Parts:
    """The text in words, and now and then one word that is taken back and written again."""
    pick, length = random.Random(words), 0
    parts: list[str | Correction] = []
    for word in made_up_text(words).split(" "):
        if pick.random() < 0.03:
            parts += ["mistake. ", Correction(length)]
        parts.append(word + " ")
        length += len(word) + 1
    return parts


def _write_and_use(
    pieces: Callable[..., AsyncGenerator[Piece[str], None]],
) -> Callable[[Parts], Outcome]:
    async def work(parts: Parts) -> Outcome:
        loop, calls = asyncio.get_running_loop(), 0
        started, first = loop.time(), 0.0

        async def written() -> AsyncIterator[str | Correction]:
            for part in parts:
                await asyncio.sleep(0.04)
                yield part

        async def stage(piece: str) -> str:
            nonlocal calls
            calls += 1
            await asyncio.sleep(0.3 + len(piece) * 0.004)
            return piece.upper()

        found = []
        async for piece in pieces(stage, written()):
            first = first or loop.time() - started
            found.append(piece)
        return Outcome(
            "".join(piece.text for piece in found),
            "".join(piece.result for piece in found),
            first,
            loop.time() - started,
            calls,
        )

    return lambda parts: run_virtual(work(parts))


SUITE = Suite(
    technique="concurrency.pipelined_pieces",
    variants=(
        Variant("the whole first", _write_and_use(baseline.whole_first)),
        Variant(
            "piece by piece",
            _write_and_use(lambda stage, source: optimized.PieceStream(stage).over(source)),
        ),
    ),
    datasets={
        "small": lambda: _parts(200),
        "medium": lambda: _parts(1000),
        "large": lambda: _parts(4000),
    },
    equivalent=lambda expected, result: (
        (expected.text, expected.result) == (result.text, result.result)
    ),
    observe=lambda outcome: {
        "first_piece_after_s": outcome.first_after,
        "done_after_s": outcome.done_after,
        "stage_calls": outcome.stage_calls,
    },
    time_is_secondary=True,
    notes="the seconds are simulated; one word every 40 ms, about half a second for a sentence",
)
