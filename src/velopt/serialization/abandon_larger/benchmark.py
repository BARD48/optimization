"""The same data compressed in three ways, the best first; once also the best last."""

from __future__ import annotations

import lzma
import random
import zlib
from collections.abc import Callable
from functools import partial
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.serialization.abandon_larger import baseline, compressed, optimized

Case = tuple[bytes, list[Callable[[], Any]]]

_BEST_FIRST: list[Callable[[], Any]] = [
    partial(zlib.compressobj, 9),
    partial(lzma.LZMACompressor, preset=1),
    partial(zlib.compressobj, 1),
    partial(zlib.compressobj, 9, strategy=zlib.Z_HUFFMAN_ONLY),
]


def _case(data: bytes, ways: list[Callable[[], Any]] = _BEST_FIRST) -> Case:
    return data, ways


def _far_repeats(size: int) -> Case:
    """A block that returns beyond zlib's window: one way is far ahead of the others."""
    data = random.Random(3).randbytes(size) * 5
    return _case(data, [_BEST_FIRST[1], _BEST_FIRST[0], _BEST_FIRST[2]])


def _with(find: Callable[..., Any]) -> Callable[[Case], tuple[int, bytes]]:
    return lambda case: tuple(find([compressed(new, case[0]) for new in case[1]]))  # type: ignore[return-value]


SUITE = Suite(
    technique="serialization.abandon_larger",
    variants=(
        Variant("finish every way", _with(baseline.smallest)),
        Variant("abandon the larger", _with(optimized.smallest)),
    ),
    datasets={
        "small": lambda: _case(text(10_000).encode()),
        "medium": lambda: _case(text(100_000).encode()),
        "large": lambda: _case(text(400_000).encode()),
        "best_last": lambda: _case(text(100_000).encode(), _BEST_FIRST[::-1]),
        "far_repeats": lambda: _far_repeats(100_000),
        "noise": lambda: _case(random.Random(2).randbytes(400_000)),
    },
    observe=lambda found: {"winner": found[0], "output_bytes": len(found[1])},
    notes="'best_last' has the worst order; in 'noise' all ways end near the same size",
)
