"""The usual way: send more and more at once, and take what passed for "the limit"."""

from __future__ import annotations

import asyncio

from velopt.measurement.limit_probe.optimized import Call


async def guess_limit(
    call: Call, target: str, *, key: str = "probe", max_parallel: int = 32
) -> int | None:
    """How many calls passed when the first was refused; ``None`` if none was.

    The number is believed to be a limit on parallel calls. There is no pause between the steps, so
    if the service counts calls per minute, the earlier steps have used up a part of them.
    """
    at_once = 1
    while at_once <= max_parallel:
        replies = await asyncio.gather(*(call(target, key) for _ in range(at_once)))
        if not all(reply.accepted for reply in replies):
            return sum(reply.accepted for reply in replies)
        at_once *= 2
    return None
