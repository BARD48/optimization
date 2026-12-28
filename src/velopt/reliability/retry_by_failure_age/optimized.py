"""How long a call took to fail says what the failure means.

A connection that is refused or cut at once is a hiccup: the next attempt will probably work, and
the first one has cost nothing. A call that fails after a long wait has met a service that cannot
keep up. Its request may still be worked on there, and a second one doubles the load.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from concurrent.futures import CancelledError as FutureCancelled
from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")

TRANSIENT: tuple[type[Exception], ...] = (ConnectionError, TimeoutError)


@dataclass(frozen=True)
class _Rules:
    repeatable: bool
    quick: float
    total: float
    pause: float
    transient: tuple[type[Exception], ...]
    on_overload: Callable[[float], object] | None

    def __post_init__(self) -> None:
        if not 0 < self.quick < self.total or self.pause < 0:
            raise ValueError("0 < quick < total and pause >= 0 must hold")
        if not all(issubclass(kind, Exception) for kind in self.transient):
            raise ValueError("transient may hold subclasses of Exception only, not a cancellation")

    def once_more(self, error: Exception, *, age: float, spent: float, first: bool) -> bool:
        """Whether to repeat after ``error``. If not, a note on it says why."""
        if isinstance(error, FutureCancelled):
            return False
        slow = age > self.quick
        if slow and self.on_overload is not None:
            self.on_overload(age)
        if not first:
            reason = "it was the second attempt"
        elif slow:
            reason = f"it took {age:.3g} s to fail, which means overload"
        elif not self.repeatable:
            reason = "the call is not repeatable"
        elif spent + self.pause >= self.total:
            reason = f"the limit of {self.total:g} s leaves no time"
        else:
            return True
        error.add_note(f"not repeated: {reason}")
        return False


def retry_quick_failures(
    call: Callable[[float], T],
    *,
    repeatable: bool,
    quick: float = 1.0,
    total: float = 30.0,
    pause: float = 0.1,
    transient: tuple[type[Exception], ...] = TRANSIENT,
    on_overload: Callable[[float], object] | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], object] = time.sleep,
) -> T:
    """Return ``call(seconds_left)``, called a second time if it failed within ``quick`` seconds.

    Only errors in ``transient`` are repeated, only once, after ``pause`` seconds, and only if you
    say that the call is ``repeatable``: that it does no harm if both attempts take effect.

    A transient error after more than ``quick`` seconds is raised at once, and
    ``on_overload(seconds)`` hears of it, for example to lower a limit. ``call`` gets the seconds
    that are left of ``total`` and must keep to them itself, as its time limit.

    The error that is raised is the last one, with a note that says why it was not repeated. The
    function has no state and may be used by many threads.
    """
    rules = _Rules(repeatable, quick, total, pause, transient, on_overload)
    began = clock()
    try:
        return call(total)
    except transient as error:
        spent = clock() - began
        if not rules.once_more(error, age=spent, spent=spent, first=True):
            raise
    sleep(pause)
    again = clock()
    try:
        return call(max(0.0, total - (again - began)))
    except transient as error:
        now = clock()
        rules.once_more(error, age=now - again, spent=now - began, first=False)
        raise


async def retry_quick_failures_async(
    call: Callable[[float], Awaitable[T]],
    *,
    repeatable: bool,
    quick: float = 1.0,
    total: float = 30.0,
    pause: float = 0.1,
    transient: tuple[type[Exception], ...] = TRANSIENT,
    on_overload: Callable[[float], object] | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
) -> T:
    """The same for a coroutine function. Here ``total`` is enforced, with a ``TimeoutError``.

    A cancellation passes through at once, during a call as well as during the pause.
    """
    rules = _Rules(repeatable, quick, total, pause, transient, on_overload)
    began = clock()
    try:
        async with asyncio.timeout(total):
            return await call(total)
    except transient as error:
        spent = clock() - began
        if not rules.once_more(error, age=spent, spent=spent, first=True):
            raise
    await sleep(pause)
    again = clock()
    left = max(0.0, total - (again - began))
    try:
        async with asyncio.timeout(left):
            return await call(left)
    except transient as error:
        now = clock()
        rules.once_more(error, age=now - again, spent=now - began, first=False)
        raise
