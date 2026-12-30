"""A semaphore that hands a freed slot to the first in line, and never puts it on the counter.

The simple semaphore adds one to a counter and wakes the first waiting task. Between the waking and
the task's next step, anybody who comes along finds the counter above zero and takes the slot. The
woken task goes back to sleep, at the end of the line. Here the slot changes hands in one step.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict


class HandoffSemaphore:
    """At most ``slots`` holders at a time, first come, first served, for tasks of one event loop.

    Use ``async with``, or ``acquire`` and ``release``. A task that is cancelled while it waits
    leaves the line; if it had just been given a slot, it passes the slot on.
    """

    def __init__(self, slots: int) -> None:
        if slots < 1:
            raise ValueError("slots must be at least 1")
        self.slots = slots
        self._held = 0
        self._line: OrderedDict[asyncio.Future[None], None] = OrderedDict()

    @property
    def held(self) -> int:
        """Slots in use. One that was granted counts, even if its new holder has yet to run."""
        return self._held

    @property
    def waiting(self) -> int:
        return len(self._line)

    async def acquire(self) -> None:
        """Take a slot, or wait in line for one."""
        if self._held < self.slots:  # then nobody waits: a freed slot goes to the line first
            self._held += 1
            return
        turn: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._line[turn] = None
        try:
            await turn
        except BaseException:
            if turn.done() and not turn.cancelled():
                self.release()  # the slot was ours already, and nobody is here to use it
            else:
                self._line.pop(turn, None)
            raise

    def release(self) -> None:
        """Give a slot back: to the first in line, or to whoever comes next if nobody waits."""
        if self._held == 0:
            raise RuntimeError("released more often than acquired")
        while self._line:
            turn, _ = self._line.popitem(last=False)
            if not turn.done():  # done here means cancelled: its task has yet to notice
                turn.set_result(None)
                return  # `held` stays as it is: the slot has only changed hands
        self._held -= 1

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, *_: object) -> None:
        self.release()
