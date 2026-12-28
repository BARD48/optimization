"""Halves by way of text, by imitating the text, and by rounding once."""

from __future__ import annotations

import math
import struct
from collections.abc import Callable
from typing import NamedTuple

from experiments.vectors.half_precision_exact import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.data import vectors

Batch = list[list[float]]
DECIMALS = 6


class Halves(NamedTuple):
    """The packed vectors, and whether they claim to be the bytes the text gives."""

    vectors: list[bytes]
    exact: bool


def _pack(pack: Callable[[list[float]], bytes], exact: bool) -> Callable[[Batch], Halves]:
    return lambda batch: Halves([pack(vector) for vector in batch], exact)


def _step(value: float) -> float:
    """The distance between neighbouring halves near ``value``."""
    exponent = math.frexp(value)[1] if value else -13
    return float(2.0 ** (max(exponent, -13) - 11))


def _equivalent(expected: Halves, result: Halves) -> bool:
    """The same bytes; or, rounded once, as close as the two extra roundings allow."""
    if result.exact:
        return expected.vectors == result.vectors
    return len(expected.vectors) == len(result.vectors) and all(
        abs(a - b) <= 0.5 * 10**-DECIMALS + max(_step(a), _step(b))
        for x, y in zip(expected.vectors, result.vectors, strict=True)
        for (a,), (b,) in zip(struct.iter_unpack("<e", x), struct.iter_unpack("<e", y), strict=True)
    )


SUITE = Suite(
    technique="vectors.half_precision_exact",
    variants=(
        Variant("through text", _pack(lambda v: baseline.half_through_text(v, DECIMALS), True)),
        Variant("text imitated", _pack(lambda v: optimized.half_like_text(v, DECIMALS), True)),
        Variant("rounded once", _pack(optimized.half_direct, False)),
    ),
    datasets={
        "small": lambda: vectors(8, 512),
        "medium": lambda: vectors(100, 1024),
        "large": lambda: vectors(500, 1536),
    },
    equivalent=_equivalent,
    notes="'text imitated' must give the same bytes; 'rounded once' may be off by a step",
)
