"""Made-up processes after a load, for each of which it is known who holds the memory."""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

from velopt.bench import Suite, Variant
from velopt.measurement.retained_memory.baseline import looks_like_a_leak
from velopt.measurement.retained_memory.optimized import (
    ALLOCATOR,
    HANDLES,
    LIVE,
    SETTLED,
    MemoryAnatomy,
    explain_retained,
)

MIB = 2**20


@dataclass(frozen=True)
class Process:
    truth: str
    cold: MemoryAnatomy
    loaded: MemoryAnatomy
    idle: MemoryAnatomy


@dataclass(frozen=True)
class Found:
    """``plain`` are the answers for the cases that resident memory alone decides rightly."""

    plain: tuple[bool, ...]
    leaks_missed: int
    false_alarms: int


def _process(pick: random.Random, truth: str) -> Process:
    cold = MemoryAnatomy(
        resident=pick.randrange(80 * MIB, 200 * MIB),
        live_python=pick.randrange(30 * MIB, 60 * MIB),
        blocks=pick.randrange(100_000, 900_000),
        allocator_used=pick.randrange(10 * MIB, 30 * MIB),
        allocator_free=pick.randrange(MIB, 4 * MIB),
        garbage=0,
        tasks=pick.randrange(1, 4),
        threads=pick.randrange(1, 9),
        handles=pick.randrange(10, 40),
    )
    assert cold.resident is not None and cold.allocator_free is not None
    assert cold.handles is not None
    load = pick.randrange(100 * MIB, 400 * MIB)
    loaded = replace(
        cold,
        resident=cold.resident + load,
        live_python=cold.live_python + load * 9 // 10,
        handles=cold.handles + 200,
    )
    stays = int(load * pick.uniform(0.3, 0.9))
    noise = pick.randrange(4 * MIB)
    idle = {
        SETTLED: replace(cold, resident=cold.resident + noise),
        LIVE: replace(cold, resident=cold.resident + stays, live_python=cold.live_python + stays),
        ALLOCATOR: replace(
            cold, resident=cold.resident + stays, allocator_free=cold.allocator_free + stays
        ),
        HANDLES: replace(cold, resident=cold.resident + noise, handles=cold.handles + 150),
    }[truth]
    return Process(truth, cold, loaded, idle)


def make_processes(count: int, seed: int = 1) -> list[Process]:
    pick = random.Random(seed)
    kinds = (SETTLED, LIVE, ALLOCATOR, HANDLES)
    return [_process(pick, kinds[number % 4]) for number in range(count)]


def _all(is_leak: Callable[[Process], bool]) -> Callable[[list[Process]], Found]:
    def run(processes: list[Process]) -> Found:
        said = [(process.truth, is_leak(process)) for process in processes]
        counts = Counter(said)
        return Found(
            plain=tuple(leak for truth, leak in said if truth in (SETTLED, LIVE)),
            leaks_missed=counts[LIVE, False] + counts[HANDLES, False],
            false_alarms=counts[SETTLED, True] + counts[ALLOCATOR, True],
        )

    return run


def by_resident(process: Process) -> bool:
    return looks_like_a_leak(process.cold.resident, process.idle.resident)


def by_owner(process: Process) -> bool:
    return explain_retained(process.cold, process.loaded, process.idle).kind in (LIVE, HANDLES)


def _facts(found: Found) -> Mapping[str, float]:
    return {"leaks_missed": found.leaks_missed, "false_alarms": found.false_alarms}


SUITE = Suite(
    technique="measurement.retained_memory",
    variants=(
        Variant("resident memory grew", _all(by_resident)),
        Variant("compare the owners", _all(by_owner)),
    ),
    datasets={
        "small": lambda: make_processes(800),
        "medium": lambda: make_processes(8_000),
        "large": lambda: make_processes(60_000),
    },
    equivalent=lambda a, b: a.plain == b.plain,
    observe=_facts,
    time_is_secondary=True,
    notes="a quarter each: settled, objects kept, room kept by the allocator, handles left open",
)
