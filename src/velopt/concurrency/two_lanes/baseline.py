"""The usual way: one limit and one queue for all jobs, small and large."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from velopt.concurrency.two_lanes.optimized import Lane

R = TypeVar("R")


class OneLane:
    """First come, first served. Every job may take whatever it needs."""

    def __init__(self, slots: int) -> None:
        self._slots = asyncio.Semaphore(slots)

    async def run(self, work: Callable[[Lane], Awaitable[R]], *, heavy: bool = False) -> R:
        async with self._slots:
            return await work("heavy")
