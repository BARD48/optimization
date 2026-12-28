"""Several workers whose library starts as many threads as its environment allows.

A stand-in plays the library: like OpenMP, it reads the variable when it is loaded, takes one thread
for each core if there is none, and divides its blocks evenly. Its threads really work outside the
interpreter lock. The workers are threads here, because starting processes would hide the rest.
"""

from __future__ import annotations

import random
import threading
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256

from velopt.bench import Suite, Variant
from velopt.concurrency.library_thread_caps import baseline, optimized

WORKERS = 4


@dataclass(frozen=True)
class Outcome:
    digests: list[list[bytes]]
    threads: int


class Library:
    def __init__(self, environment: dict[str, str]) -> None:
        self.threads = int(environment.get(optimized.GENERAL, optimized.usable_cores()))

    def digest(self, blocks: list[bytes]) -> list[bytes]:
        digests = [b""] * len(blocks)

        def part(first: int) -> None:
            for number in range(first, len(blocks), self.threads):
                digests[number] = sha256(blocks[number]).digest()

        team = [threading.Thread(target=part, args=(first,)) for first in range(self.threads)]
        for thread in team:
            thread.start()
        for thread in team:
            thread.join()
        return digests


def _work(environment_for: Callable[..., dict[str, str]]) -> Callable[[list[bytes]], Outcome]:
    def run(blocks: list[bytes]) -> Outcome:
        libraries = [Library(environment_for(WORKERS, base={})) for _ in range(WORKERS)]
        found: list[list[bytes]] = [[] for _ in libraries]

        def worker(number: int) -> None:
            found[number] = libraries[number].digest(blocks)

        workers = [threading.Thread(target=worker, args=(n,)) for n in range(WORKERS)]
        for thread in workers:
            thread.start()
        for thread in workers:
            thread.join()
        return Outcome(found, sum(library.threads for library in libraries))

    return run


def _blocks(count: int) -> list[bytes]:
    pick = random.Random(count)
    return [pick.randbytes(16_384) for _ in range(count)]


SUITE = Suite(
    technique="concurrency.library_thread_caps",
    variants=(
        Variant("environment as it is", _work(baseline.child_environment)),
        Variant("share of the cores", _work(optimized.child_environment)),
    ),
    datasets={
        "small": lambda: _blocks(32),
        "medium": lambda: _blocks(256),
        "large": lambda: _blocks(1500),
    },
    equivalent=lambda expected, result: expected.digests == result.digests,
    observe=lambda outcome: {"library_threads": outcome.threads},
    time_is_secondary=True,
    notes=f"{WORKERS} workers with a stand-in for a native library; the threads of all together",
)
