"""A server with four slots: the load test, the estimate, and people simulated in virtual time."""

from __future__ import annotations

import asyncio
import random
import statistics
from dataclasses import dataclass

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.people_from_rate import baseline, people_per_unit

SLOTS = 4
SERVICE = 0.5


@dataclass(frozen=True)
class Load:
    """What the simulated server did: requests per second and the median time of an answer."""

    rate: float
    answer: float


def simulate(people: int, pause: float, *, seconds: float = 600, seed: int = 1) -> Load:
    """``people`` who ask, wait, pause (around ``pause`` seconds) and ask again."""

    async def run() -> Load:
        loop = asyncio.get_running_loop()
        slots = asyncio.Semaphore(SLOTS)
        end = loop.time() + seconds
        answers: list[float] = []

        async def person(number: int) -> None:
            pick = random.Random(f"{seed}:{number}")
            await asyncio.sleep(pick.uniform(0, pause))
            while loop.time() < end:
                asked = loop.time()
                async with slots:
                    await asyncio.sleep(SERVICE)
                answers.append(loop.time() - asked)
                await asyncio.sleep(pause * pick.uniform(0.5, 1.5))

        await asyncio.gather(*(person(number) for number in range(people)))
        return Load(len(answers) / seconds, statistics.median(answers))

    return run_virtual(run())


def main() -> None:
    clients = 8
    load = simulate(clients, pause=0.0)
    print(f"load test with {clients} clients: {load.rate:.1f} requests per second")
    pause = 20.0
    estimate = people_per_unit(
        load.rate,
        SERVICE,
        pauses=[pause * 0.5, pause, pause * 1.5],
        efficiency=0.8,
        saturated=True,
        within_latency_limit=True,
    )
    print("estimate:", estimate)
    for label, people in (
        ("clients as people", baseline.people_as_clients(clients)),
        ("estimate", int(estimate.people or 0)),
        ("twice the estimate", 2 * int(estimate.people or 0)),
    ):
        carried = simulate(people, pause)
        print(
            f"{label}: {people} people use {carried.rate / load.rate:.0%} of the capacity, "
            f"answer {carried.answer:.2f} s"
        )


if __name__ == "__main__":
    main()
