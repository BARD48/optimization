"""Threads take turns: each makes many blocks, frees most of them, and stays alive.

With an arena for each thread, the blocks that one has freed cannot serve the next. The setting is
read when a program starts, so each run is a process of its own.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from experiments.memory.fewer_arenas import baseline, optimized
from velopt.bench import Suite, Variant

CHILD = """
import sys, threading, zlib

def resident():
    try:
        with open("/proc/self/status") as status:
            return next(int(line.split()[1]) * 1024 for line in status if line[:6] == "VmRSS:")
    except OSError:
        return None

count, blocks = int(sys.argv[1]), int(sys.argv[2])
kept, checksums = [], [0] * count
turn, ready, leave = threading.Lock(), threading.Semaphore(0), threading.Event()

def work(number):
    with turn:
        made = [bytes([(number + at) % 256]) * 5000 for at in range(blocks)]
        for block in made:
            checksums[number] = zlib.crc32(block, checksums[number])
        kept.extend(made[::50])
        del made, block
    ready.release()
    leave.wait()

threads = [threading.Thread(target=work, args=(number,)) for number in range(count)]
before = resident()
for thread in threads:
    thread.start()
for thread in threads:
    ready.acquire()
after = resident()
leave.set()
for thread in threads:
    thread.join()
print(zlib.crc32(repr(checksums).encode()), sum(map(len, kept)),
      "unknown" if before is None else after - before)
"""


@dataclass(frozen=True)
class Load:
    threads: int
    blocks: int


@dataclass(frozen=True)
class Outcome:
    checksum: int
    kept: int
    retained: int | None


def in_child(load: Load, environment: dict[str, str]) -> Outcome:
    """Run the work in a fresh process with ``environment``."""
    done = subprocess.run(
        [sys.executable, "-I", "-S", "-c", CHILD, str(load.threads), str(load.blocks)],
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
    technique="memory.fewer_arenas",
    variants=(
        Variant("default", _run(baseline.plain_environment)),
        *(
            Variant(
                f"{arenas} arena{'s' * (arenas > 1)}",
                _run(partial(optimized.arena_environment, arenas)),
                unavailable=_unavailable,
            )
            for arenas in (1, 2, 4)
        ),
    ),
    datasets={
        "small": lambda: Load(4, 500),
        "medium": lambda: Load(8, 3000),
        "large": lambda: Load(16, 8000),
    },
    equivalent=lambda expected, result: (
        (expected.checksum, expected.kept) == (result.checksum, result.kept)
    ),
    observe=_retained,
    time_is_secondary=True,
    notes="retained_bytes is resident memory gained while all threads are idle; the work suits few"
    " arenas, because the threads never allocate at the same time",
)
