"""A lane for light jobs and one for heavy jobs, so that a few heavy ones cannot block the rest.

With one queue, as many heavy jobs as there are slots are enough to make every small job wait for
minutes. Two lanes with limits of their own keep a path open. And because a job's weight is a guess,
a light job that turns out to be heavy may say so, and is done again in the right lane.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Literal, TypeVar

R = TypeVar("R")
Lane = Literal["light", "heavy"]


class TooHeavy(Exception):
    """A job in the light lane raises this when it needs more than the light lane should give."""


class TwoLanes:
    """Runs async jobs, at most ``light`` and ``heavy`` of each kind at a time, first come first
    served within a lane. For the tasks of one event loop.

    ``ran_light``, ``ran_heavy`` and ``escalated`` count jobs begun in each lane and jobs that moved
    from the light lane to the heavy one.
    """

    def __init__(self, light: int, heavy: int) -> None:
        if light < 1 or heavy < 1:
            raise ValueError("each lane needs at least 1 slot")
        self._light = asyncio.Semaphore(light)
        self._heavy = asyncio.Semaphore(heavy)
        self.ran_light = self.ran_heavy = self.escalated = 0

    async def run(self, work: Callable[[Lane], Awaitable[R]], *, heavy: bool = False) -> R:
        """Await ``work(lane)`` in the light lane, or in the heavy one if ``heavy``.

        ``work`` learns its lane, so that it can keep to a small limit in the light one and raise
        :class:`TooHeavy` there. It is then called once more, in the heavy lane, after its light
        slot was given back. Any other error, and ``TooHeavy`` in the heavy lane, is the caller's.
        """
        if not heavy:
            async with self._light:
                self.ran_light += 1
                try:
                    return await work("light")
                except TooHeavy:
                    self.escalated += 1
        # Outside the block above: a job never holds a light slot while it waits for a heavy one.
        async with self._heavy:
            self.ran_heavy += 1
            return await work("heavy")
