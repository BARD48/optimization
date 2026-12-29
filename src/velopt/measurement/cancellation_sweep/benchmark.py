"""One cancellation at one moment against a sweep, over a pool with and without a fault."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.measurement.cancellation_sweep import baseline, optimized
from velopt.measurement.cancellation_sweep.optimized import Trial


class Pool:
    """Connections that are prepared on the way out, in two further steps."""

    def __init__(self, size: int = 2, *, careful: bool = True) -> None:
        self.free, self.size, self.careful = list(range(size)), size, careful

    async def _prepare(self) -> None:
        await asyncio.sleep(0)  # send the setting
        await asyncio.sleep(0)  # read the answer

    async def acquire(self) -> int:
        connection = self.free.pop()
        try:
            await self._prepare()
        except BaseException:
            if self.careful:
                self.free.append(connection)
            raise
        return connection

    def release(self, connection: int) -> None:
        self.free.append(connection)


def lease(pool: Pool, work: int) -> Trial:
    """Lease a connection, use it for ``work`` turns and give it back."""

    async def operation() -> None:
        connection = await pool.acquire()
        try:
            for _ in range(work):
                await asyncio.sleep(0)
        finally:
            pool.release(connection)

    def check() -> list[str]:
        lost = pool.size - len(pool.free)
        return [f"{lost} connection lost"] if lost else []

    return Trial(operation, check)


@dataclass(frozen=True)
class Found:
    sound: int
    faulty: int


def _trial(work: int, careful: bool) -> Trial:
    return lease(Pool(careful=careful), work)


def _once(work: int) -> Found:
    async def run() -> Found:
        # A test cancels "while the connection is in use", the moment that comes to mind.
        sound = await baseline.cancel_once_after(_trial(work, True), turns=3)
        faulty = await baseline.cancel_once_after(_trial(work, False), turns=3)
        return Found(len(sound), len(faulty))

    return run_virtual(run(), strict=True)


def _sweep(work: int) -> Found:
    async def run() -> Found:
        found = []
        for careful in (True, False):
            report = await optimized.sweep_cancellations(partial(_trial, work, careful))
            found.append(len(report.failures))
        return Found(*found)

    return run_virtual(run(), strict=True)


def _facts(found: Found) -> Mapping[str, float]:
    return {"places_found_faulty": found.faulty, "places_found_sound": found.sound}


def _data(work: int) -> Callable[[], int]:
    return lambda: work


SUITE = Suite(
    technique="measurement.cancellation_sweep",
    variants=(Variant("one cancellation", _once), Variant("sweep", _sweep)),
    datasets={"small": _data(3), "medium": _data(30), "large": _data(200)},
    equivalent=lambda a, b: a.sound == b.sound == 0,
    observe=_facts,
    time_is_secondary=True,
    notes="places_found_faulty: places at which the faulty pool was seen to lose a connection; "
    "a sweep runs the operation once for each turn",
)
