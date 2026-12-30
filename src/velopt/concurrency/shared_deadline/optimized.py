"""One deadline for a whole request, handed from step to step.

With a timeout for each step, three steps of up to ten seconds make half a minute, long after the
caller has gone. A deadline is a moment, not a duration: every step sees how much is left, takes at
most that, and leaves a reserve for what has to come after it.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

R = TypeVar("R")


class DeadlineExceeded(TimeoutError):
    """The time of the whole request is over."""


class Deadline:
    """A moment on a monotonic clock by which everything has to be done. Immutable.

    Changes of the wall clock do not move it. Another process has another clock, so send
    :attr:`remaining`, a number of seconds, and make a new deadline from it there; pickling does
    exactly that. Safe to share between threads and tasks.
    """

    __slots__ = ("_at", "_clock")

    def __init__(self, at: float, clock: Callable[[], float] = time.monotonic) -> None:
        """``at`` is a reading of ``clock``. Usually :meth:`after` is what you want."""
        if math.isnan(at):
            raise ValueError("a deadline must be a number")
        self._at = at
        self._clock = clock

    @classmethod
    def after(cls, seconds: float, *, clock: Callable[[], float] = time.monotonic) -> Deadline:
        """A deadline ``seconds`` from now. ``math.inf`` means never."""
        return cls(clock() + _duration("seconds", seconds), clock)

    @property
    def remaining(self) -> float:
        """Seconds left, never below 0."""
        return max(0.0, self._at - self._clock())

    @property
    def expired(self) -> bool:
        return self.remaining == 0

    def child(self, own: float = math.inf, *, reserve: float = 0.0) -> Deadline:
        """The deadline of one step: ``own`` seconds from now, or earlier if this one is.

        ``reserve`` seconds of what is left are kept back for the steps after it. A child never ends
        after its parent, however deep the nesting.
        """
        latest = self._at - _duration("reserve", reserve)
        return Deadline(min(latest, self._clock() + _duration("own", own)), self._clock)

    def timeout(self, own: float = math.inf, *, reserve: float = 0.0) -> float:
        """The same as a number of seconds, for a library that takes a timeout.

        Raises :class:`DeadlineExceeded` if nothing is left, so that the step is not even begun.
        """
        left = self.child(own, reserve=reserve).remaining
        if left == 0:
            raise DeadlineExceeded("no time is left for this step")
        return left

    async def run(self, work: Callable[[], Awaitable[R]]) -> R:
        """Await ``work()`` and cancel it at the deadline. If that has passed, do not call it.

        Raises :class:`DeadlineExceeded` in both cases. A ``TimeoutError`` of ``work`` itself is
        passed on as it is.
        """
        seconds = self.timeout()
        try:
            async with asyncio.timeout(None if seconds == math.inf else seconds) as scope:
                return await work()
        except TimeoutError as error:
            if scope.expired():
                raise DeadlineExceeded("the deadline passed during this step") from error
            raise

    def __reduce__(self) -> tuple[Any, ...]:
        return Deadline.after, (self.remaining,)

    def __repr__(self) -> str:
        return f"<Deadline in {self.remaining:.3f} s>"


def _duration(name: str, seconds: float) -> float:
    if not seconds >= 0:  # also refuses "not a number"
        raise ValueError(f"{name} must be a number from 0 up, not {seconds!r}")
    return seconds
