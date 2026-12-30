"""Fingerprints compared with a limit: mostly strangers, and as the worst case near copies only."""

from __future__ import annotations

import random
from functools import partial

from velopt.bench import Suite, Variant
from velopt.indexing.bounded_mismatch import baseline, optimized

LIMIT = 8
Pairs = list[tuple[bytes, bytes]]


def _changed(pick: random.Random, data: bytes, places: int) -> bytes:
    copy = bytearray(data)
    for place in pick.sample(range(len(data)), places):
        copy[place] ^= 1
    return bytes(copy)


def _data(count: int, copies: float = 0.1, size: int = 256) -> Pairs:
    """Pairs of random bytes; the share ``copies`` of them differs in only 0 to 9 places."""
    pick = random.Random(count)
    pairs = []
    for _ in range(count):
        original = pick.randbytes(size)
        near = pick.random() < copies
        other = _changed(pick, original, pick.randrange(10)) if near else pick.randbytes(size)
        pairs.append((original, other))
    return pairs


def _count_all(pairs: Pairs) -> list[bool]:
    return [baseline.within_mismatches(a, b, LIMIT) for a, b in pairs]


def _stop_early(pairs: Pairs) -> list[bool]:
    return [optimized.within_mismatches(a, b, LIMIT) for a, b in pairs]


SUITE = Suite(
    technique="indexing.bounded_mismatch",
    variants=(Variant("count all", _count_all), Variant("stop when decided", _stop_early)),
    datasets={
        "small": partial(_data, 200),
        "medium": partial(_data, 5_000),
        "large": partial(_data, 20_000),
        "near_copies": partial(_data, 5_000, copies=1.0),
    },
    observe=lambda answers: {"within_the_limit": sum(answers)},
    notes="256 elements a pair, at most 8 mismatches; near_copies is the worst case",
)
