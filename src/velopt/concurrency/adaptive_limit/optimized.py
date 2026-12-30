"""A concurrency limit that finds its own height: additive increase, multiplicative decrease.

:class:`LimitControl` decides, without a clock or an event loop of its own. :class:`AdaptiveLimit`
is the gate in front of the calls. What counts as overload is for the caller to say: a refusal, an
error, an answer that took too long.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress


class LimitControl:
    """The rule. Feed it one signal for each finished call and read ``limit``."""

    def __init__(
        self,
        start: int,
        *,
        floor: int = 1,
        ceiling: int = 1000,
        increase: float = 1.0,
        decrease: float = 0.5,
        window: float = 1.0,
    ) -> None:
        """``increase`` is added once for each ``limit`` good calls; an overload multiplies by
        ``decrease``, at most once in ``window`` seconds."""
        if not 1 <= floor <= start <= ceiling:
            raise ValueError("1 <= floor <= start <= ceiling must hold")
        if increase <= 0 or not 0 < decrease < 1 or window < 0:
            raise ValueError("increase > 0, 0 < decrease < 1 and window >= 0 must hold")
        self._value = float(start)
        self._floor, self._ceiling = floor, ceiling
        self._increase, self._decrease, self._window = increase, decrease, window
        self._quiet_until = float("-inf")

    @property
    def limit(self) -> int:
        return int(self._value)

    def signal(self, overloaded: bool | None, *, binding: bool, now: float) -> int:
        """Take in how one call went and return the limit from now on.

        ``None`` means that nothing is known and changes nothing. A good call raises the limit only
        if the limit was ``binding``: a limit that nobody reaches has not been tested. All the
        overloads within one window come from the same mistake and lower the limit once.
        """
        if overloaded is None:
            return self.limit
        if overloaded:
            if now >= self._quiet_until:
                self._value = max(self._floor, self._value * self._decrease)
                self._quiet_until = now + self._window
        elif binding:
            self._value = min(self._ceiling, self._value + self._increase / self._value)
        return self.limit


class Slot:
    """One running call. Set ``overloaded`` to ``True`` or ``False`` once you know."""

    __slots__ = ("overloaded",)

    def __init__(self) -> None:
        self.overloaded: bool | None = None


class AdaptiveLimit:
    """An async gate whose width is set by a :class:`LimitControl`.

    Waiting calls enter in the order they came. After a decrease the running calls finish, and
    nobody enters until their number is below the new limit. For one event loop; not thread-safe.
    """

    def __init__(self, control: LimitControl, *, clock: Callable[[], float] = time.monotonic):
        self._control = control
        self._clock = clock
        self._running = 0
        self._line: deque[asyncio.Future[None]] = deque()

    @property
    def limit(self) -> int:
        return self._control.limit

    @property
    def running(self) -> int:
        return self._running

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[Slot]:
        """Wait for a place. The signal is read from the slot when the block ends.

        A block that ends without setting ``overloaded``, also by an error or a cancellation, does
        not move the limit.
        """
        await self._enter()
        slot = Slot()
        try:
            yield slot
        finally:
            binding = self._running >= self._control.limit
            self._control.signal(slot.overloaded, binding=binding, now=self._clock())
            self._running -= 1
            self._admit()

    async def _enter(self) -> None:
        if not self._line and self._running < self._control.limit:
            self._running += 1
            return
        turn = asyncio.get_running_loop().create_future()
        self._line.append(turn)
        try:
            await turn
        except asyncio.CancelledError:
            if turn.done() and not turn.cancelled():
                self._running -= 1  # the place came together with the cancellation
            else:
                with suppress(ValueError):
                    self._line.remove(turn)
            self._admit()
            raise

    def _admit(self) -> None:
        while self._line and self._running < self._control.limit:
            turn = self._line.popleft()
            if not turn.done():
                self._running += 1
                turn.set_result(None)
