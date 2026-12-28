"""Batches of similar pages, written as PNG at level 9 or at a level chosen on the first page."""

from __future__ import annotations

import struct
import zlib
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import RawImage, raw_image
from velopt.imaging.compression_level import baseline, optimized
from velopt.imaging.direct_png.optimized import encode_png

Batch = list[RawImage]


@dataclass(frozen=True)
class Written:
    """The files of one batch and the level they were written with."""

    level: int
    files: list[bytes]


def _batches(width: int, height: int, count: int = 3) -> list[Batch]:
    return [[raw_image(kind, width, height)] * count for kind in ("text", "scan", "photo")]


def write_all(choose: Callable[[bytes], int]) -> Callable[[list[Batch]], list[Written]]:
    """One level for each batch, picked from a few rows of its first page."""

    def run(batches: list[Batch]) -> list[Written]:
        written = []
        for batch in batches:
            first = batch[0]
            sample = optimized.sample_rows(first.pixels, first.stride, first.height)
            level = choose(sample)
            files = [encode_png(p.pixels, p.width, p.height, p.mode, level=level) for p in batch]
            written.append(Written(level, files))
        return written

    return run


def rows_of(data: bytes) -> bytes:
    """The uncompressed rows inside a PNG, read chunk by chunk."""
    at, body = 8, b""
    while at < len(data):
        (length,) = struct.unpack(">I", data[at : at + 4])
        if data[at + 4 : at + 8] == b"IDAT":
            body += data[at + 8 : at + 8 + length]
        at += length + 12
    return zlib.decompress(body)


def same_pixels(expected: list[Written], result: list[Written]) -> bool:
    """Every file of every batch must hold the same rows."""
    return all(
        rows_of(a) == rows_of(b)
        for one, other in zip(expected, result, strict=True)
        for a, b in zip(one.files, other.files, strict=True)
    )


def _observe(written: list[Written]) -> dict[str, float]:
    facts: dict[str, float] = {}
    for kind, batch in zip(("text", "scan", "photo"), written, strict=True):
        facts[f"{kind}_level"] = batch.level
        facts[f"{kind}_bytes"] = len(batch.files[0])
    return facts


SUITE = Suite(
    technique="imaging.compression_level",
    variants=(
        Variant("level 9", write_all(baseline.choose_level)),
        Variant("chosen", write_all(optimized.choose_level)),
        Variant("chosen, thrifty", write_all(lambda s: optimized.choose_level(s, worth=50_000))),
    ),
    datasets={
        "small": lambda: _batches(70, 60),
        "medium": lambda: _batches(160, 140),
        "large": lambda: _batches(240, 200),
    },
    equivalent=same_pixels,
    observe=_observe,
    notes="the time of the trials is included; levels follow the machine's own speed",
)
