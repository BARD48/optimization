"""Bursts of requests with long pauses: is the service there during the pauses?"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.on_demand_service.baseline import AlwaysOn
from velopt.reliability.on_demand_service.example import request, server_command
from velopt.reliability.on_demand_service.optimized import OnDemandService


@dataclass(frozen=True)
class Load:
    bursts: int
    requests: int


@dataclass(frozen=True)
class Outcome:
    answers: list[tuple[int, bytes]]
    resident_pauses: int
    pauses: int


async def _burst(port: int, number: int, load: Load) -> list[tuple[int, bytes]]:
    paths = (f"/{number}/{part}" for part in range(load.requests))
    return list(await asyncio.gather(*(request(port, path) for path in paths)))


def _always(load: Load) -> Outcome:
    async def run() -> Outcome:
        answers, resident = [], 0
        async with AlwaysOn(server_command) as service:
            for number in range(load.bursts):
                answers += await _burst(service.port, number, load)
                resident += service.running
        return Outcome(answers, resident, load.bursts)

    return asyncio.run(run())


def _on_demand(load: Load) -> Outcome:
    async def run() -> Outcome:
        answers, resident = [], 0
        async with OnDemandService(server_command, idle=0.0) as service:
            port = await service.listen()
            for number in range(load.bursts):
                answers += await _burst(port, number, load)
                # The pause is as long as the service needs to notice it.
                deadline = asyncio.get_running_loop().time() + 5
                while service.running and asyncio.get_running_loop().time() < deadline:
                    await asyncio.sleep(0.005)
                resident += service.running
        return Outcome(answers, resident, load.bursts)

    return asyncio.run(run())


SUITE = Suite(
    technique="reliability.on_demand_service",
    variants=(Variant("always on", _always), Variant("on demand", _on_demand)),
    datasets={
        "small": lambda: Load(1, 3),
        "medium": lambda: Load(2, 4),
        "large": lambda: Load(3, 5),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {
        "pauses": outcome.pauses,
        "resident_pauses": outcome.resident_pauses,
    },
    time_is_secondary=True,
    notes="each burst after a pause pays for a start of the service; that is the price",
)
