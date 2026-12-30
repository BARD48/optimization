"""Read blocks into a buffer, a new one or a pooled one for each."""

from __future__ import annotations

import io
import random
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.memory.buffer_pool import baseline, optimized


@dataclass(frozen=True)
class Blocks:
    data: bytes
    sizes: list[int]


def _blocks(count: int, largest: int) -> Blocks:
    pick = random.Random(largest)
    return Blocks(
        pick.randbytes(largest), [pick.randint(largest // 2, largest) for _ in range(count)]
    )


def _read_all(pool: baseline.NewBuffers | optimized.BufferPool, blocks: Blocks) -> list[bytes]:
    found = []
    for size in blocks.sizes:
        with pool.take(size) as view:
            io.BytesIO(blocks.data).readinto(view)
            found.append(bytes(view[:16]) + bytes(view[-16:]))
    return found


SUITE = Suite(
    technique="memory.buffer_pool",
    variants=(
        Variant("new buffer", lambda blocks: _read_all(baseline.NewBuffers(), blocks)),
        Variant("pool", lambda blocks: _read_all(optimized.BufferPool(), blocks)),
        Variant("pool, zeroed", lambda blocks: _read_all(optimized.BufferPool(zero=True), blocks)),
    ),
    datasets={
        "small": lambda: _blocks(40, 1 << 16),
        "medium": lambda: _blocks(60, 1 << 20),
        "large": lambda: _blocks(100, 1 << 22),
    },
    notes="each run starts with an empty pool; filling the buffer is part of the time",
)
