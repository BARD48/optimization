"""Build many blocks, keep a few, and see how large the process stays.

What stays depends on everything the process did before, so it is measured in a fresh process for
each variant: ``python -m experiments.memory.heap_trim.benchmark <variant> <blocks>``.
"""

from __future__ import annotations

import gc
import os
import subprocess
import sys
import zlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from experiments.memory.heap_trim import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.measurement.process_memory.optimized import process_memory

CHUNK = 500


@dataclass(frozen=True)
class Result:
    variant: str
    blocks: int
    kept: list[bytes]
    checksum: int


def _work(numbers: Iterable[int]) -> tuple[list[bytes], int]:
    """Two blocks for each number; one small block in a hundred lives on, between the free ones."""
    blocks = [(n.to_bytes(4, "big") * 750, n.to_bytes(4, "big") * 200) for n in numbers]
    kept = [small for at, (_, small) in enumerate(blocks) if at % 100 == 0]
    return kept, sum(zlib.crc32(large) for large, _ in blocks)


def _at_once(blocks: int) -> tuple[list[bytes], int]:
    return baseline.run(lambda: _work(range(blocks)))


def _trimmed(blocks: int) -> tuple[list[bytes], int]:
    return optimized.run_and_trim(lambda: _work(range(blocks)))


def _chunked(blocks: int) -> tuple[list[bytes], int]:
    kept: list[bytes] = []
    checksum = 0
    for numbers in optimized.in_chunks(range(blocks), CHUNK):
        some, part = _work(numbers)
        kept += some
        checksum += part
    return kept, checksum


WORK: dict[str, Callable[[int], tuple[list[bytes], int]]] = {
    "all at once": _at_once,
    "all at once, trimmed": _trimmed,
    "in chunks": _chunked,
}


def _retained(result: Result) -> dict[str, float]:
    """Resident memory a fresh process has gained when the work is over and its result is held."""
    done = subprocess.run(
        [sys.executable, "-m", __name__, result.variant, str(result.blocks)],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, sys.path))},
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    return {"retained_bytes": float(done.stdout)} if done.stdout.strip() != "None" else {}


def _variant(name: str, unavailable: Callable[[], str | None] | None = None) -> Variant:
    def run(blocks: int) -> Result:
        return Result(name, blocks, *WORK[name](blocks))

    return Variant(name, run, unavailable=unavailable)


SUITE = Suite(
    technique="memory.heap_trim",
    variants=(
        _variant("all at once"),
        _variant("all at once, trimmed", optimized.trim_unavailable),
        _variant("in chunks"),
    ),
    datasets={
        "small": lambda: 2000,
        "medium": lambda: 10_000,
        "large": lambda: 40_000,
    },
    equivalent=lambda a, b: (a.kept, a.checksum) == (b.kept, b.checksum),
    observe=_retained,
    time_is_secondary=True,
    notes="retained_bytes is resident memory gained by a fresh process after the work",
)


def main() -> None:
    name, blocks = sys.argv[1], int(sys.argv[2])
    WORK[name](CHUNK)  # so that code and first arenas are not counted
    gc.collect()
    before = process_memory().rss
    result = WORK[name](blocks)
    gc.collect()
    after = process_memory().rss
    print(None if before is None or after is None else after - before)
    del result


if __name__ == "__main__":
    main()
