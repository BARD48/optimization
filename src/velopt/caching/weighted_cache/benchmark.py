"""Documents of very different sizes, read again and again through a cache."""

from __future__ import annotations

import random
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.weighted_cache import WeightedCache
from velopt.caching.weighted_cache.baseline import CountedCache

ENTRIES = 64
BUDGET = 512 * 1024


@dataclass(frozen=True)
class Reads:
    packed: dict[int, bytes]
    order: list[int]


@dataclass(frozen=True)
class Outcome:
    checksums: list[int]
    most_bytes: int
    unpacked: int


def make(documents: int, reads: int, seed: int = 1) -> Reads:
    """Most documents are small, one in ten is large. Reading one means unpacking it."""
    pick = random.Random(seed)
    packed = {}
    for number in range(documents):
        size = pick.randint(100_000, 300_000) if number % 10 == 0 else pick.randint(200, 4_000)
        packed[number] = zlib.compress(pick.randbytes(50) * (size // 50), 1)
    order = [min(int(pick.paretovariate(0.6)), documents) - 1 for _ in range(reads)]
    return Reads(packed, order)


def _through(make_cache: Callable[[], Any]) -> Callable[[Reads], Outcome]:
    def run(work: Reads) -> Outcome:
        cache = make_cache()
        held: dict[int, int] = {}
        checksums, most, unpacked = [], 0, 0
        for number in work.order:
            document = cache.get(number)
            if document is None:
                document = zlib.decompress(work.packed[number])
                unpacked += 1
                held[number] = len(document)
                cache.set(number, document)
                if isinstance(cache, WeightedCache):
                    most = max(most, cache.weight)
                else:
                    held = {key: size for key, size in held.items() if key in cache._entries}
                    most = max(most, sum(held.values()))
            checksums.append(len(document) + document[0] + document[-1])
        return Outcome(checksums, most, unpacked)

    return run


SUITE = Suite(
    technique="caching.weighted_cache",
    variants=(
        Variant("last 64 values", _through(lambda: CountedCache(ENTRIES))),
        Variant(
            "budget of 512 KiB",
            _through(lambda: WeightedCache(BUDGET, weigh=len, max_entries=ENTRIES)),
        ),
    ),
    datasets={
        "small": lambda: make(100, 400),
        "medium": lambda: make(300, 3_000),
        "large": lambda: make(1_000, 20_000),
    },
    equivalent=lambda expected, result: expected.checksums == result.checksums,
    observe=lambda r: {"most_bytes_held": r.most_bytes, "unpacked": r.unpacked},
    time_is_secondary=True,
    notes="the point is most_bytes_held; a smaller cache unpacks more often, and that takes time",
)
