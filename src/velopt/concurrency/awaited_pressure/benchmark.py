"""Bulk work that steps aside while someone waits, next to requests that use the same quota."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.awaited_pressure import baseline, optimized
from velopt.concurrency.yield_to_foreground.optimized import ForegroundAware

WORKERS = 8
#: The quota lets one call pass every so many seconds. A call then takes its own time.
SPACING, CALL_SECONDS = 0.4, 2.5
Ledger = baseline.OneCounter | optimized.WaitLedger


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    bulk_seconds: float
    request_waits: list[float]


def _service(make: Callable[[], Ledger]) -> Callable[[int], Outcome]:
    async def work(pieces: int) -> Outcome:
        loop, ledger, next_pass, waits = asyncio.get_running_loop(), make(), 0.0, []
        limits = ForegroundAware(
            WORKERS, settle=2, pressure=lambda: min(1, ledger.awaited / 2), clock=loop.time
        )
        began = loop.time()

        async def call() -> float:
            nonlocal next_pass
            asked = loop.time()
            mine = next_pass = max(asked, next_pass + SPACING)
            with ledger.waiting():
                await asyncio.sleep(mine - asked)
            await asyncio.sleep(CALL_SECONDS)
            return mine - asked

        async def bulk(piece: int) -> int:
            async with limits.background():
                with optimized.background_work():
                    await call()
            return piece * piece

        async def requests() -> None:
            while True:
                await asyncio.sleep(30)
                waits.extend(await asyncio.gather(*(call() for _ in range(3))))

        live = asyncio.create_task(requests())
        answers = await asyncio.gather(*(bulk(piece) for piece in range(pieces)))
        seconds = loop.time() - began
        live.cancel()
        await asyncio.wait([live])
        return Outcome(answers, seconds, waits)

    return lambda pieces: run_virtual(work(pieces))


SUITE = Suite(
    technique="concurrency.awaited_pressure",
    variants=(
        Variant("one counter", _service(baseline.OneCounter)),
        Variant("awaited and unawaited apart", _service(optimized.WaitLedger)),
    ),
    datasets={"small": lambda: 100, "medium": lambda: 500, "large": lambda: 2500},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "bulk_done_after_s": round(outcome.bulk_seconds, 1),
        "request_wait_ms": round(1000 * sum(outcome.request_waits) / len(outcome.request_waits)),
    },
    time_is_secondary=True,
    notes="all seconds are simulated; a quota with evenly spaced calls, and a limiter that "
    "takes slots from the bulk work while someone waits",
)
