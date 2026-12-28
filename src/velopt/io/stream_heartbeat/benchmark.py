"""A stream with a long pause before some of its items."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.io.stream_heartbeat.baseline import without_heartbeat
from velopt.io.stream_heartbeat.optimized import with_heartbeat

INTERVAL = 0.02
PAUSE = 0.12
BEAT = b": still here\n\n"
Wrap = Callable[[AsyncIterator[bytes]], AsyncGenerator[bytes, None]]


@dataclass(frozen=True)
class Outcome:
    items: list[bytes]
    beats: int
    longest_silence: float


@dataclass(frozen=True)
class Stream:
    items: int
    #: Every so many items there is a pause.
    pause_every: int


async def _produce(stream: Stream) -> AsyncIterator[bytes]:
    for number in range(stream.items):
        if number % stream.pause_every == stream.pause_every - 1:
            await asyncio.sleep(PAUSE)
        yield b"data: %d\n\n" % number


async def _receive(stream: Stream, wrap: Wrap) -> Outcome:
    items, beats, longest, last = [], 0, 0.0, time.perf_counter()
    async with aclosing(wrap(_produce(stream))) as received:
        async for piece in received:
            now = time.perf_counter()
            longest, last = max(longest, now - last), now
            if piece == BEAT:
                beats += 1
            else:
                items.append(piece)
    return Outcome(items, beats, longest)


def _with(wrap: Wrap) -> Callable[[Stream], Outcome]:
    return lambda stream: asyncio.run(_receive(stream, wrap))


SUITE = Suite(
    technique="io.stream_heartbeat",
    variants=(
        Variant("silent", _with(without_heartbeat)),
        Variant("heartbeat", _with(lambda source: with_heartbeat(source, INTERVAL, BEAT))),
    ),
    datasets={
        "small": lambda: Stream(items=10, pause_every=10),
        "medium": lambda: Stream(items=200, pause_every=100),
        "large": lambda: Stream(items=5_000, pause_every=1_000),
    },
    equivalent=lambda expected, result: expected.items == result.items,
    observe=lambda result: {
        "longest_silence_ms": round(result.longest_silence * 1000, 1),
        "beats": result.beats,
    },
    time_is_secondary=True,
    notes="the time is mostly the pauses of the source; what matters is the longest silence",
)
