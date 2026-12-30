"""A child frees many large buffers. How much of them does the process still hold?

The settings are read when a program starts, so each run is a process of its own. Between the
large buffers it makes small ones that stay, as a cache or a result list would.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.memory.allocator_setup import baseline, optimized

CHILD = """
import sys, zlib

def resident():
    try:
        with open("/proc/self/status") as status:
            return next(int(line.split()[1]) * 1024 for line in status if line[:6] == "VmRSS:")
    except OSError:
        return None

count, size = int(sys.argv[1]), int(sys.argv[2])
before = resident()
checksum = zlib.crc32(b"one buffer larger than the others comes first" * (size // 10))
buffers, kept = [], []
for number in range(count):
    buffers.append(bytes([number % 256]) * size)
    kept.append(bytes([number % 256]) * 2000)
while buffers:
    checksum = zlib.crc32(buffers.pop(), checksum)
after = resident()
print(checksum, sum(map(len, kept)), "unknown" if before is None else after - before)
"""


@dataclass(frozen=True)
class Load:
    count: int
    size: int


@dataclass(frozen=True)
class Outcome:
    checksum: int
    kept: int
    retained: int | None


def in_child(load: Load, environment: dict[str, str]) -> Outcome:
    """Run the work in a fresh process with ``environment``."""
    done = subprocess.run(
        [sys.executable, "-I", "-S", "-c", CHILD, str(load.count), str(load.size)],
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    checksum, kept, retained = done.stdout.split()
    return Outcome(int(checksum), int(kept), None if retained == "unknown" else int(retained))


def _run(environment: Callable[[], dict[str, str]]) -> Callable[[Load], Outcome]:
    return lambda load: in_child(load, environment())


def _unavailable() -> str | None:
    return None if optimized.supported() else "needs glibc on Linux"


def _retained(result: Outcome) -> dict[str, float]:
    return {} if result.retained is None else {"retained_bytes": result.retained}


SUITE = Suite(
    technique="memory.allocator_setup",
    variants=(
        Variant("adapting threshold", _run(baseline.plain_environment)),
        Variant("fixed threshold", _run(optimized.allocator_environment), unavailable=_unavailable),
    ),
    datasets={
        "small": lambda: Load(16, 256 * 1024),
        "medium": lambda: Load(64, 1024 * 1024),
        "large": lambda: Load(200, 1024 * 1024),
    },
    equivalent=lambda expected, result: (
        (expected.checksum, expected.kept) == (result.checksum, result.kept)
    ),
    observe=_retained,
    time_is_secondary=True,
    notes="retained_bytes is resident memory the child has gained when all large buffers are freed;"
    " the time includes starting a process",
)
