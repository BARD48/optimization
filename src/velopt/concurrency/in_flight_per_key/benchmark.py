"""One greedy client and many quiet ones behind the same global limit.

A refused client comes back after the time it was told, so in the end everybody is served in both
variants. Times are turns of the event loop, the same on every machine.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.in_flight_per_key.baseline import NoKeyLimit
from velopt.concurrency.in_flight_per_key.optimized import PerKeyLimit, TooManyInFlight

SLOTS = 8
TURNS = 30


@dataclass(frozen=True)
class Work:
    greedy: int
    quiet: int


@dataclass(frozen=True)
class Outcome:
    served: list[str]
    quiet_waits: list[int]
    refused: int


async def _main(limit: Any, work: Work) -> Outcome:
    slots, now, refused = asyncio.Semaphore(SLOTS), 0, 0
    served, waits = [], []
    alarms: dict[int, asyncio.Event] = {}

    async def clock() -> None:
        nonlocal now
        while True:
            now += 1
            if now in alarms:
                alarms.pop(now).set()
            await asyncio.sleep(0)

    async def wait_until(turn: int) -> None:
        if turn > now:
            await alarms.setdefault(turn, asyncio.Event()).wait()

    async def serve(client: str, number: int, pause: asyncio.Future[int]) -> None:
        """The service: says at once whether the request is accepted, then works on it."""
        asked = now
        try:
            with limit.admit(client):
                pause.set_result(0)
                async with slots:
                    for _ in range(TURNS):
                        await asyncio.sleep(0)
        except TooManyInFlight as refusal:
            pause.set_result(int(refusal.retry_after))
            return
        served.append(f"{client} {number}")
        if client != "greedy":
            waits.append(now - asked)

    async def client(name: str, count: int, start: int) -> None:
        """Sends without waiting for answers, but keeps to the pause it is told after a refusal."""
        nonlocal refused
        await wait_until(start)
        for number in range(count):
            while True:
                answer: asyncio.Future[int] = asyncio.get_running_loop().create_future()
                group.create_task(serve(name, number, answer))
                if not (pause := await answer):
                    break
                refused += 1
                await wait_until(now + pause)

    ticking = asyncio.create_task(clock())
    async with asyncio.TaskGroup() as group:
        group.create_task(client("greedy", work.greedy, 0))
        for number in range(work.quiet):
            group.create_task(client(f"quiet {number}", 1, 100 + 10 * number))
    ticking.cancel()
    return Outcome(sorted(served), sorted(waits), refused)


def _variant(make: Callable[[], Any]) -> Callable[[Work], Outcome]:
    return lambda work: asyncio.run(_main(make(), work))


SUITE = Suite(
    technique="concurrency.in_flight_per_key",
    variants=(
        Variant("only a limit for all", _variant(NoKeyLimit)),
        Variant("and 4 for each key", _variant(lambda: PerKeyLimit(4, retry_after=TURNS))),
    ),
    datasets={
        "small": lambda: Work(60, 10),
        "medium": lambda: Work(300, 40),
        "large": lambda: Work(1_000, 100),
    },
    equivalent=lambda expected, result: expected.served == result.served,
    observe=lambda outcome: {
        "quiet_median": outcome.quiet_waits[len(outcome.quiet_waits) // 2],
        "quiet_worst": outcome.quiet_waits[-1],
        "refused": outcome.refused,
    },
    time_is_secondary=True,
    notes="waits in turns of the event loop; the greedy client pays with refusals and patience",
)
