"""Decide before any work is done who runs, who waits and who had better come back later.

Whoever is let in at once gets a share of a machine that has none left, and many requests then
fail half way. A waiting room lets only so many run, tells the others where they stand, and
refuses when the line is full or the start would come too late.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Callable
from contextlib import suppress
from typing import Self


class RoomFull(RuntimeError):
    """The line is as long as it may be."""


class StartTooLate(RuntimeError):
    """The work cannot begin in the time the caller has."""


class Place:
    """One request, waiting or running. Use it with ``async with``, or give it back with
    :meth:`leave`. Made by :meth:`WaitingRoom.enter`."""

    def __init__(self, room: WaitingRoom, latest: float | None) -> None:
        self._room, self._latest = room, latest
        self._turn: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._began: float | None = None
        self._left = False

    @property
    def position(self) -> int:
        """0: it may run. 1: the next one to run, and so on."""
        with suppress(ValueError):
            return self._room._line.index(self) + 1
        return 0

    @property
    def estimate(self) -> float:
        """Seconds until the work can begin, judging by how long others have taken."""
        return self.position * self._room.average / self._room.places

    async def __aenter__(self) -> Self:
        """Wait for the turn. :class:`StartTooLate` if it does not come in time."""
        if self._left or self._began is not None:
            raise RuntimeError("a place is good for one use")
        try:
            if not self._turn.done():
                async with asyncio.timeout_at(self._latest):
                    await self._turn
        except TimeoutError:
            self.leave()
            raise StartTooLate("the turn did not come in time") from None
        except BaseException:
            self.leave()
            raise
        self._began = self._room._clock()
        return self

    async def __aexit__(self, *_: object) -> None:
        self.leave()

    def leave(self) -> None:
        """Give the place back, running or waiting. Doing it twice does no harm."""
        if self._left:
            return
        self._left = True
        room = self._room
        if self._turn.done() and not self._turn.cancelled():
            room._running -= 1
            if self._began is not None:
                room._learn(room._clock() - self._began)
        else:
            self._turn.cancel()
            with suppress(ValueError):
                room._line.remove(self)
        room._admit()


class WaitingRoom:
    """Lets ``places`` requests run and ``waiting`` more stand in line, in order of arrival.

    ``expected`` is the first guess of how many seconds a request takes. Every request that ran
    moves the average towards its own time. For one event loop; it is not thread-safe.
    """

    def __init__(
        self,
        *,
        places: int,
        waiting: int,
        expected: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if places < 1 or waiting < 0 or expected <= 0:
            raise ValueError("places >= 1, waiting >= 0 and expected > 0 must hold")
        self.places, self._length = places, waiting
        #: Seconds a request takes on average; recent ones count more.
        self.average = expected
        self._clock = clock
        self._running = 0
        self._line: deque[Place] = deque()

    @property
    def running(self) -> int:
        return self._running

    @property
    def waiting(self) -> int:
        return len(self._line)

    def enter(self, *, start_within: float | None = None) -> Place:
        """Take a place, without waiting for the turn, or be refused before any work is done.

        ``start_within``: seconds the caller can wait for the start. Raises :class:`RoomFull`, or
        :class:`StartTooLate` if by the present average the turn would come later than that. A
        place that is not used must be given back with :meth:`Place.leave`.
        """
        free = self._running < self.places and not self._line
        if not free:
            if len(self._line) >= self._length:
                raise RoomFull(f"{self._running} are running and {len(self._line)} are waiting")
            estimate = (len(self._line) + 1) * self.average / self.places
            if start_within is not None and estimate > start_within:
                raise StartTooLate(f"it would begin in about {estimate:.3g} s")
        latest = None
        if start_within is not None:
            latest = asyncio.get_running_loop().time() + start_within
        place = Place(self, latest)
        self._line.append(place)
        if free:
            self._admit()
        return place

    def _admit(self) -> None:
        while self._line and self._running < self.places:
            place = self._line.popleft()
            if not place._turn.done():
                self._running += 1
                place._turn.set_result(None)

    def _learn(self, seconds: float) -> None:
        self.average += (seconds - self.average) / 5
