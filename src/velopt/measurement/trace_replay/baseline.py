"""The usual way: a small set of requests, shuffled and sent as fast as they are answered."""

from __future__ import annotations

import random
from collections.abc import Awaitable, Callable, Sequence

from velopt.measurement.trace_replay.optimized import TracedRequest


async def send_shuffled(
    trace: Sequence[TracedRequest],
    send: Callable[[TracedRequest], Awaitable[object]],
    *,
    distinct: int = 50,
    seed: int = 0,
) -> int:
    """Take the first ``distinct`` requests, send as many as ``trace`` has, in random order."""
    pick = random.Random(seed)
    chosen = trace[:distinct]
    for _ in trace:
        await send(pick.choice(chosen))
    return len(trace)
