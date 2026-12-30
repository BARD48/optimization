"""The usual way: every request goes the thorough way."""

from __future__ import annotations

from collections import Counter

from velopt.concurrency.effort_router.optimized import Decide, Effort, T


async def always_deep(
    request: T, decide: Decide[T], *, shares: Counter[str] | None = None
) -> Effort:
    if shares is not None:
        shares["deep"] += 1
    return Effort.DEEP
