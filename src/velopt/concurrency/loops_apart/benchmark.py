"""Four replicas of a server, each with the same two periodic loops, in virtual time."""

from __future__ import annotations

import asyncio
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.loops_apart import baseline, optimized

REPLICAS = 4
INTERVAL = 10.0


@dataclass(frozen=True)
class Outcome:
    covered: frozenset[tuple[str, int]]
    rounds: int


def _simulate(seconds: float, leased: bool) -> Outcome:
    async def main(path: Path) -> Outcome:
        loop = asyncio.get_running_loop()
        start = loop.time()
        done: list[tuple[str, int]] = []
        stop = asyncio.Event()

        def step(name: str) -> Callable:
            async def round_() -> None:
                done.append((name, int((loop.time() - start) / INTERVAL + 0.5)))

            return round_

        leases = []
        async with asyncio.TaskGroup() as group:
            for replica in range(REPLICAS):
                loops = {name: (INTERVAL, step(name)) for name in ("cleanup", "report")}
                if not leased:
                    group.create_task(baseline.loops_inside(loops, stop))
                    continue
                lease = optimized.SqliteLease(
                    path, "loops", ttl=30.0, owner=f"replica-{replica}", clock=loop.time
                )
                leases.append(lease)
                host = optimized.LoopHost(lease)
                for name, (interval, round_) in loops.items():
                    host.add(name, interval, round_)
                group.create_task(host.run(stop))
            await asyncio.sleep(seconds - INTERVAL / 2)
            stop.set()
        for lease in leases:
            lease.close()
        return Outcome(frozenset(done), len(done))

    with tempfile.TemporaryDirectory() as folder:
        return run_virtual(main(Path(folder) / "lease.db"))


def _run(leased: bool) -> Callable[[float], Outcome]:
    return lambda seconds: _simulate(seconds, leased)


SUITE = Suite(
    technique="concurrency.loops_apart",
    variants=(
        Variant("loops in every replica", _run(False)),
        Variant("one owner by lease", _run(True)),
    ),
    datasets={
        "small": lambda: 60.0,
        "medium": lambda: 200.0,
        "large": lambda: 600.0,
    },
    equivalent=lambda expected, result: expected.covered == result.covered,
    observe=lambda outcome: {"rounds_run": outcome.rounds},
    time_is_secondary=True,
    notes="the same intervals are covered; how often each round is run is the point",
)
