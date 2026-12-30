"""Five runs over the same documents, of which some are too large to be taken."""

from __future__ import annotations

import hashlib
import random
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.remember_refused.baseline import NoMemory
from velopt.reliability.remember_refused.optimized import RefusalMemory, Refused

LIMIT = 100_000
RUNS = 5


@dataclass(frozen=True)
class Swept:
    accepted: list[str]
    fetched: int
    fetched_bytes: int


def documents(count: int) -> dict[str, int]:
    """Name and size. One of ten is far above the limit."""
    pick = random.Random(count)
    return {
        f"document {number}": 400_000 if number % 10 == 3 else pick.randint(1_000, 20_000)
        for number in range(count)
    }


def _sweep(open_memory: Callable[[Path], NoMemory | RefusalMemory]) -> Callable[..., Swept]:
    def run(sizes: dict[str, int]) -> Swept:
        accepted, fetched, fetched_bytes = [], 0, 0
        with tempfile.TemporaryDirectory() as folder:
            for _ in range(RUNS):
                memory = open_memory(Path(folder) / "refused.json")
                for name, size in sizes.items():

                    def fetch(size: int = size) -> str:
                        nonlocal fetched, fetched_bytes
                        content = bytes(size)  # stands for a download
                        fetched += 1
                        fetched_bytes += size
                        if size > LIMIT:
                            raise Refused("too large")
                        return hashlib.sha256(content).hexdigest()

                    try:
                        accepted.append(memory.attempt(name, "v1", fetch))
                    except Refused:
                        continue
                if isinstance(memory, RefusalMemory):
                    memory.save()
        return Swept(accepted, fetched, fetched_bytes)

    return run


SUITE = Suite(
    technique="reliability.remember_refused",
    variants=(
        Variant("try everything", _sweep(lambda path: NoMemory())),
        Variant("remember refusals", _sweep(lambda path: RefusalMemory(path, {"limit": LIMIT}))),
    ),
    datasets={
        "small": lambda: documents(100),
        "medium": lambda: documents(1_000),
        "large": lambda: documents(5_000),
    },
    equivalent=lambda a, b: a.accepted == b.accepted,
    observe=lambda swept: {"fetched": swept.fetched, "fetched_bytes": swept.fetched_bytes},
    time_is_secondary=True,
    notes="a fetch only allocates memory here; with a real download the time follows the bytes",
)
