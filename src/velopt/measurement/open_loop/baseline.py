"""The usual load script: send, wait for the answer, note the time, send the next one."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable


async def run_load(
    send: Callable[[int], Awaitable[object]],
    requests: int,
    clock: Callable[[], float] = time.perf_counter,
) -> list[float]:
    """The seconds between sending and answer, for each request."""
    latencies = []
    for number in range(requests):
        start = clock()
        await send(number)
        latencies.append(clock() - start)
    return latencies
