"""One set of slots for urgent and background work, with a guaranteed share for each.

With a single semaphore background work fills every slot, and an urgent request waits for the end of
some long job. With strict priority background work stands still whenever there is enough urgent
work. Two small guarantees solve both: background never takes the last slots, and as long as it has
fewer than its share, it is next. Everything between belongs to whoever needs it, urgent first.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class PriorityLimiter:
    """At most ``slots`` holders, urgent ones first, for the tasks of one event loop.

    Background work never holds more than ``slots - urgent_reserved``, so an urgent request finds a
    slot at once unless other urgent work has them. While background work waits and holds fewer
    than ``background_reserved``, it gets the next free slot, so it always moves on. Within each
    class the order is first come, first served.

    The only slots that stay free while somebody waits are those reserved for urgent work.
    """

    def __init__(
        self, slots: int, *, urgent_reserved: int = 1, background_reserved: int = 1
    ) -> None:
        if min(urgent_reserved, background_reserved) < 0:
            raise ValueError("a reserve must not be negative")
        if urgent_reserved >= slots or urgent_reserved + background_reserved > slots:
            raise ValueError("the reserves must fit into the slots and leave one for background")
        self._slots = slots
        self._most_background = slots - urgent_reserved
        self._background_share = background_reserved
        # Both by class: index True is urgent, False is background.
        self._held = [0, 0]
        self._lines: tuple[OrderedDict[asyncio.Future[None], None], ...] = (
            OrderedDict(),
            OrderedDict(),
        )

    def held(self, *, urgent: bool) -> int:
        """Slots this class holds now, including those granted a moment ago."""
        return self._held[urgent]

    def waiting(self, *, urgent: bool) -> int:
        return len(self._lines[urgent])

    @asynccontextmanager
    async def slot(self, *, urgent: bool = False) -> AsyncIterator[None]:
        """Hold a slot for an ``async with`` block."""
        await self.acquire(urgent=urgent)
        try:
            yield
        finally:
            self.release(urgent=urgent)

    async def acquire(self, *, urgent: bool = False) -> None:
        """Take a slot, or wait in the line of this class. Safe to cancel."""
        turn: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._lines[urgent][turn] = None
        self._grant()
        try:
            if not turn.done():
                await turn
        except BaseException:
            if turn.done() and not turn.cancelled():
                self.release(urgent=urgent)  # granted already, and nobody is here to use it
            else:
                self._lines[urgent].pop(turn, None)
            raise

    def release(self, *, urgent: bool = False) -> None:
        """Give back a slot that was taken with the same ``urgent``."""
        if not self._held[urgent]:
            raise RuntimeError("released more often than acquired")
        self._held[urgent] -= 1
        self._grant()

    def _grant(self) -> None:
        """Hand out free slots to those in line for as long as the rules allow it."""
        while (urgent := self._next()) is not None:
            turn, _ = self._lines[urgent].popitem(last=False)
            turn.set_result(None)
            self._held[urgent] += 1

    def _next(self) -> bool | None:
        """The class that gets the next slot, or ``None``. All rules are here."""
        if sum(self._held) == self._slots:
            return None
        for line in self._lines:
            while line and next(iter(line)).done():
                line.popitem(last=False)  # cancelled: its task has yet to notice
        background, urgent = map(bool, self._lines)
        background = background and self._held[False] < self._most_background
        if background and self._held[False] < self._background_share:
            return False
        if urgent:
            return True
        return False if background else None
