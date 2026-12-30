"""Streams of many small pieces, with their trace written as lines of JSON."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import asdict, dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.measurement.record_per_stream.baseline import trace_pieces
from velopt.measurement.record_per_stream.optimized import record_stream

Wrap = Callable[[AsyncIterator[str], Callable[[Any], object]], AsyncIterator[str]]


@dataclass(frozen=True)
class Outcome:
    text: str
    records: int
    trace_bytes: int


async def _pieces(stream: list[str]) -> AsyncIterator[str]:
    for piece in stream:
        yield piece


async def _read(streams: list[list[str]], wrap: Wrap | None) -> Outcome:
    trace: list[str] = []

    def emit(record: Any) -> None:
        trace.append(json.dumps(asdict(record)))

    text = []
    for stream in streams:
        source: AsyncIterator[str] = _pieces(stream)
        async for piece in source if wrap is None else wrap(source, emit):
            text.append(piece)
    return Outcome("".join(text), len(trace), sum(map(len, trace)))


def _variant(name: str, wrap: Wrap | None) -> Variant:
    return Variant(name, lambda streams: asyncio.run(_read(streams, wrap)))


def make_streams(count: int, pieces: int) -> list[list[str]]:
    vocabulary = words(count * pieces)
    return [vocabulary[n * pieces : (n + 1) * pieces] for n in range(count)]


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {"records": outcome.records, "trace_bytes": outcome.trace_bytes}


SUITE = Suite(
    technique="measurement.record_per_stream",
    variants=(
        _variant("event per piece", trace_pieces),
        _variant("record per stream", record_stream),
        _variant("no telemetry", None),
    ),
    datasets={
        "small": lambda: make_streams(4, 500),
        "medium": lambda: make_streams(20, 1_000),
        "large": lambda: make_streams(60, 2_000),
    },
    equivalent=lambda a, b: a.text == b.text,
    observe=_facts,
    notes="all variants must deliver the same text; the last one is the price of reading alone",
)
