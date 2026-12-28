"""Two ways to the same answer: a preferred one with few places, and an alternative.

A call takes the preferred way if it gets a place there, or one in a short line. All others take
the alternative at once. After several failures in a row the preferred way rests, and a single call
then finds out whether it works again.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@dataclass
class RouteCounts:
    """Where the calls went. A call whose preferred way failed is counted there as well."""

    preferred: int = 0
    #: No place and no room in the line.
    overflowed: int = 0
    #: The preferred way was resting.
    avoided: int = 0
    failed: int = 0


class OverflowRoute(Generic[T]):
    """Call it like the two functions behind it, which must give equivalent results.

    For one event loop; it is not thread-safe.
    """

    def __init__(
        self,
        preferred: Callable[..., Awaitable[T]],
        alternative: Callable[..., Awaitable[T]],
        *,
        running: int,
        waiting: int = 0,
        failures: int = 3,
        rest: float = 30.0,
        errors: tuple[type[Exception], ...] = (Exception,),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """``running`` calls use the preferred way at a time and ``waiting`` more stand in line.

        After ``failures`` failures in a row it rests for ``rest`` seconds. Only ``errors`` are
        failures of the way; any other error is raised to the caller and changes nothing.
        """
        if running < 1 or waiting < 0 or failures < 1 or rest < 0:
            raise ValueError("running >= 1, waiting >= 0, failures >= 1, rest >= 0 must hold")
        self.counts = RouteCounts()
        self._preferred, self._alternative = preferred, alternative
        self._places, self._line_length = running, waiting
        self._failures, self._rest, self._errors, self._clock = failures, rest, errors, clock
        self._running = 0
        self._line: deque[asyncio.Future[bool]] = deque()
        self._failed_in_a_row = 0
        self._rest_until: float | None = None
        self._probing = False

    @property
    def resting(self) -> bool:
        """Whether the preferred way is avoided. It ends when a call has worked again."""
        return self._rest_until is not None

    async def __call__(self, *args: Any, **kwargs: Any) -> T:
        """Return the result of the preferred way or, if it is full, resting or fails, the other.

        An error of the alternative is raised.
        """
        probe = self.resting
        if await self._enter():
            self.counts.preferred += 1
            try:
                result = await self._preferred(*args, **kwargs)
            except self._errors:
                self._failed(probe)
            else:
                self._worked(probe)
                return result
            finally:
                self._running -= 1
                if probe:
                    self._probing = False
                self._admit()
        return await self._alternative(*args, **kwargs)

    async def _enter(self) -> bool:
        if self._rest_until is not None:
            if self._probing or self._clock() < self._rest_until:
                self.counts.avoided += 1
                return False
            self._probing = True
        elif self._running >= self._places or self._line:
            if len(self._line) >= self._line_length:
                self.counts.overflowed += 1
                return False
            return await self._wait_in_line()
        self._running += 1
        return True

    async def _wait_in_line(self) -> bool:
        turn = asyncio.get_running_loop().create_future()
        self._line.append(turn)
        try:
            return await turn
        except asyncio.CancelledError:
            if turn.done() and not turn.cancelled():
                self._running -= turn.result()  # the place came together with the cancellation
            else:
                with suppress(ValueError):
                    self._line.remove(turn)
            self._admit()
            raise

    def _admit(self) -> None:
        while self._line and not self.resting and self._running < self._places:
            turn = self._line.popleft()
            if not turn.done():
                self._running += 1
                turn.set_result(True)

    def _worked(self, probe: bool) -> None:
        if probe or not self.resting:
            self._failed_in_a_row = 0
            self._rest_until = None

    def _failed(self, probe: bool) -> None:
        self.counts.failed += 1
        if self.resting and not probe:
            return  # a call from before the rest; only the probe decides now
        self._failed_in_a_row += 1
        if probe or self._failed_in_a_row >= self._failures:
            self._rest_until = self._clock() + self._rest
            while self._line:
                turn = self._line.popleft()
                if not turn.done():
                    self.counts.avoided += 1
                    turn.set_result(False)
