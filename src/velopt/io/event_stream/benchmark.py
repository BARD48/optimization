"""The same stream twice: in chunks that end with an event, and in chunks of 1000 bytes.

The first result is what the variants must agree on. From the second, the events that did not
arrive as they were sent are counted.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.io.event_stream.baseline import ChunkParser
from velopt.io.event_stream.optimized import Event, EventStreamParser

Parser = ChunkParser | EventStreamParser


@dataclass(frozen=True)
class Outcome:
    events: list[Event]
    broken_when_cut: int


def _whole_events(count: int) -> list[bytes]:
    return [
        "\r\n".join(
            (
                "event: row",
                f"id: {row['id']}",
                f"data: {row['name']}",
                f"data: {row['note']}",
                "\r\n",
            )
        ).encode()
        for row in records(count)
    ]


def _parse(parser: Parser, chunks: list[bytes]) -> list[Event]:
    return [event for chunk in chunks for event in parser.feed(chunk)]


def _with(make: Callable[[], Parser]) -> Callable[[list[bytes]], Outcome]:
    def run(chunks: list[bytes]) -> Outcome:
        events = _parse(make(), chunks)
        stream = b"".join(chunks)
        cut = [stream[at : at + 1000] for at in range(0, len(stream), 1000)]
        arrived = set(_parse(make(), cut))
        return Outcome(events, sum(event not in arrived for event in events))

    return run


SUITE = Suite(
    technique="io.event_stream",
    variants=(
        Variant("each chunk by itself", _with(ChunkParser)),
        Variant("state kept", _with(EventStreamParser)),
    ),
    datasets={
        "small": lambda: _whole_events(300),
        "medium": lambda: _whole_events(3_000),
        "large": lambda: _whole_events(20_000),
    },
    equivalent=lambda expected, result: expected.events == result.events,
    observe=lambda result: {
        "events": len(result.events),
        "broken_when_cut": result.broken_when_cut,
    },
    time_is_secondary=True,
    notes="broken_when_cut: events lost or damaged when the chunks end anywhere",
)
