"""Rows from a generator into a file object: the whole text, or pieces."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.serialization.piecewise_dump import baseline, optimized

Rows = tuple[int, list[str]]


class Sink:
    """Stands for a file or a socket: takes the bytes and keeps only their hash and their sizes."""

    def __init__(self) -> None:
        self.hash = hashlib.sha256()
        self.largest = 0

    def write(self, data: bytes) -> int:
        self.hash.update(data)
        self.largest = max(self.largest, len(data))
        return len(data)


def _rows(rows: Rows) -> Iterator[dict[str, Any]]:
    count, pool = rows
    for number in range(count):
        yield {"id": number, "score": number / 7, "name": pool[number % 1000], "tags": pool[:6]}


def _write(write: Callable[..., int]) -> Callable[[Rows], tuple[int, str, int]]:
    def run(rows: Rows) -> tuple[int, str, int]:
        sink = Sink()
        size = write(sink, _rows(rows))
        return size, sink.hash.hexdigest(), sink.largest

    return run


SUITE = Suite(
    technique="serialization.piecewise_dump",
    variants=(
        Variant("all at once", _write(baseline.write_json_array)),
        Variant("in pieces", _write(optimized.write_json_array)),
    ),
    datasets={
        "small": lambda: (2_000, words(1000)),
        "medium": lambda: (20_000, words(1000)),
        "large": lambda: (100_000, words(1000)),
    },
    equivalent=lambda expected, result: bool(expected[:2] == result[:2]),
    observe=lambda result: {"bytes": result[0], "largest_write": result[2]},
    time_is_secondary=True,
    notes="compare the peak of memory; both write the same bytes, compared by hash",
)
