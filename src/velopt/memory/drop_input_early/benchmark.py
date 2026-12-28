"""Many requests wait at the same time, each with a payload it has already used."""

from __future__ import annotations

import asyncio
import weakref
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.memory.drop_input_early import baseline, optimized


class Payload(bytearray):
    """A bytearray that can be watched through a weak reference."""


@dataclass(frozen=True)
class Load:
    requests: int
    payload_bytes: int


def _serve(holder: Callable[[Payload], Any]) -> Callable[[Load], dict[str, Any]]:
    async def serve(load: Load) -> dict[str, Any]:
        everybody_waits, waiting = asyncio.Event(), 0
        payloads: list[weakref.ref[Payload]] = []
        alive = 0

        async def slow_service(checksum: int) -> int:
            """Answers when all requests have arrived, and counts the payloads at that moment."""
            nonlocal waiting, alive
            waiting += 1
            if waiting == load.requests:
                alive = sum(payload() is not None for payload in payloads)
                everybody_waits.set()
            await everybody_waits.wait()
            return checksum ^ 1

        async def handle(request: Any) -> int:
            checksum = zlib.crc32(request.take())
            return await slow_service(checksum)

        def receive(number: int) -> Any:
            payload = Payload(number.to_bytes(4, "big") * (load.payload_bytes // 4))
            payloads.append(weakref.ref(payload))
            return holder(payload)

        async with asyncio.TaskGroup() as group:
            tasks = []
            for number in range(load.requests):
                tasks.append(group.create_task(handle(receive(number))))
                await asyncio.sleep(0)  # each request is at work before the next one arrives
        return {"answers": [task.result() for task in tasks], "alive": alive}

    return lambda load: asyncio.run(serve(load))


SUITE = Suite(
    technique="memory.drop_input_early",
    variants=(
        Variant("payload kept", _serve(baseline.Kept)),
        Variant("payload handed over", _serve(optimized.Handoff)),
    ),
    datasets={
        "small": lambda: Load(20, 1 << 16),
        "medium": lambda: Load(100, 1 << 18),
        "large": lambda: Load(400, 1 << 18),
    },
    equivalent=lambda expected, result: expected["answers"] == result["answers"],
    observe=lambda result: {"payloads_alive_during_wait": result["alive"]},
    time_is_secondary=True,
    notes="payloads_alive_during_wait is counted when every request waits for the service",
)
