"""Collect a stream of chunks, then read it back in blocks."""

from __future__ import annotations

import random
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from typing import IO

from velopt.bench import Suite, Variant
from velopt.memory.spill_to_disk import baseline, optimized

THRESHOLD = 1 << 18


@dataclass(frozen=True)
class Stream:
    chunk: bytes
    count: int

    def __iter__(self) -> Iterator[bytes]:
        return (self.chunk for _ in range(self.count))


def _stream(count: int) -> Stream:
    return Stream(random.Random(count).randbytes(1 << 16), count)


def _read_back(file: IO[bytes] | optimized.SpillBuffer) -> tuple[int, int]:
    size, checksum = 0, 0
    while block := file.read(1 << 16):
        size += len(block)
        checksum = zlib.crc32(block, checksum)
    return size, checksum


def _in_memory(stream: Stream) -> tuple[int, int]:
    with baseline.collect(stream) as file:
        return _read_back(file)


def _spilled(stream: Stream) -> tuple[int, int]:
    with optimized.SpillBuffer(THRESHOLD) as file:
        for chunk in stream:
            file.write(chunk)
        file.seek(0)
        return _read_back(file)


SUITE = Suite(
    technique="memory.spill_to_disk",
    variants=(Variant("memory", _in_memory), Variant("spill at 256 KiB", _spilled)),
    datasets={
        "small": lambda: _stream(2),
        "medium": lambda: _stream(160),
        "large": lambda: _stream(1000),
    },
    observe=lambda result: {"content_bytes": result[0]},
    time_is_secondary=True,
    notes="compare the python peak with content_bytes; the small stream stays below the threshold",
)
