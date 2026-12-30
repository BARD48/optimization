"""Twice as many requests as a machine can serve, from clients that give up after 10 seconds."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.waiting_room import baseline, optimized
from velopt.concurrency.waiting_room.optimized import RoomFull, StartTooLate

CORES, PATIENCE, WORK, STEP = 4, 10.0, 1.0, 0.25


@dataclass(frozen=True)
class Outcome:
    #: Each request's answer, or ``"refused"`` or ``"failed"``.
    results: list[int | str]
    wasted: float

    def count(self, what: str) -> int:
        return self.results.count(what)

    @property
    def finished(self) -> int:
        return sum(isinstance(result, int) for result in self.results)


def _serve(make: Callable[[], Any]) -> Callable[[int], Outcome]:
    async def work(count: int) -> Outcome:
        door, wasted = make(), 0.0

        async def request(number: int) -> int | str:
            nonlocal wasted
            await asyncio.sleep(number / 8)  # eight arrive each second, four can be served
            done = 0.0
            try:
                async with asyncio.timeout(PATIENCE):
                    async with door.enter(start_within=PATIENCE - 1.5 * WORK):
                        while done < WORK:
                            await asyncio.sleep(STEP)
                            done += STEP * min(1.0, CORES / door.running)
                        return number * number
            except (RoomFull, StartTooLate):
                return "refused"
            except TimeoutError:
                wasted += done
                return "failed"

        results = await asyncio.gather(*(request(number) for number in range(count)))
        return Outcome(results, wasted)

    return lambda count: run_virtual(work(count))


def _room() -> Any:
    clock = asyncio.get_running_loop().time
    return optimized.WaitingRoom(places=CORES, waiting=40, expected=WORK, clock=clock)


def consistent(expected: Outcome, result: Outcome) -> bool:
    """Every request has an outcome, and whoever got an answer got the right one."""
    return len(expected.results) == len(result.results) and all(
        answer == number * number
        for outcome in (expected, result)
        for number, answer in enumerate(outcome.results)
        if isinstance(answer, int)
    )


SUITE = Suite(
    technique="concurrency.waiting_room",
    variants=(
        Variant("let everybody in", _serve(baseline.OpenDoor)),
        Variant("waiting room", _serve(_room)),
    ),
    datasets={"small": lambda: 80, "medium": lambda: 200, "large": lambda: 500},
    equivalent=consistent,
    observe=lambda outcome: {
        "finished": outcome.finished,
        "refused_early": outcome.count("refused"),
        "failed_midway": outcome.count("failed"),
        "wasted_work_s": outcome.wasted,
    },
    time_is_secondary=True,
    notes="simulated: four cores are shared by all that run; 8 requests arrive a second, "
    "each needs 1 s of a core, and clients wait 10 s",
)
