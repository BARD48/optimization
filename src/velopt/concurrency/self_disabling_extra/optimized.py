"""An optional extra that is only there while the service can afford it.

A preview is pleasant as long as it costs nothing. On a slow service it takes the place of the call
that matters. How fast that call was the last time tells which of the two is the case, so the
extra needs no setting: it waits for a fast main call, and goes away after a slow one.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Coroutine, Hashable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

T = TypeVar("T")


def _log(error: Exception) -> None:
    logging.getLogger(__name__).info("an optional extra failed", exc_info=error)


@dataclass
class _Target:
    fast: bool = False  # how the last main call went
    off_until: float = float("-inf")
    running: asyncio.Task[None] | None = None


class OptionalExtra:
    """Decides for each target (a service, a model, a device) whether extras may run.

    They may once a main call took at most ``fast`` seconds. After a slower one they are off for
    ``again_after`` seconds, and then until the last main call was fast. No more than one extra runs
    at a time for each target; one that is cancelled counts until it has ended.

    ``on_error(error)`` hears of an extra that fails; without it, that is logged as information.
    Nothing else happens then. At most ``max_targets`` are remembered. For one event loop.
    """

    def __init__(
        self,
        *,
        fast: float,
        again_after: float = 60.0,
        max_targets: int = 1000,
        on_error: Callable[[Exception], object] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if fast <= 0 or again_after < 0 or max_targets < 1:
            raise ValueError("fast > 0, again_after >= 0 and max_targets >= 1 must hold")
        self._fast, self._again_after, self._max_targets = fast, again_after, max_targets
        self._on_error = on_error or _log
        self._clock = clock
        self._targets: OrderedDict[Hashable, _Target] = OrderedDict()
        self._tasks: set[asyncio.Task[None]] = set()

    def allowed(self, target: Hashable = None) -> bool:
        """Whether an extra would be started at this moment."""
        state = self._state(target)
        return state.fast and state.running is None and self._clock() >= state.off_until

    def view(self, target: Hashable, show: Callable[[T], object]) -> LiveView[T]:
        """Begin one result, shown by ``show``: first perhaps extras, then the final value."""
        return LiveView(self, target, show)

    async def aclose(self) -> None:
        """Cancel the extras that still run and wait for them."""
        for task in self._tasks:
            task.cancel()
        while self._tasks:
            await asyncio.wait(self._tasks)

    def _state(self, target: Hashable) -> _Target:
        state = self._targets.get(target)
        if state is None:
            if len(self._targets) >= self._max_targets:
                idle = (key for key, one in self._targets.items() if one.running is None)
                self._targets.pop(next(idle, None), None)
            state = self._targets[target] = _Target()
        self._targets.move_to_end(target)
        return state

    def _start(self, target: Hashable, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        state, task = self._state(target), asyncio.ensure_future(work)

        def over(_: object) -> None:
            state.running = None
            self._tasks.discard(task)

        state.running = task
        self._tasks.add(task)
        task.add_done_callback(over)
        return task

    def _judge(self, target: Hashable, seconds: float, *, succeeded: bool) -> None:
        state = self._state(target)
        if seconds > self._fast:
            state.fast, state.off_until = False, self._clock() + self._again_after
        elif succeeded:  # a quick failure says nothing about the speed
            state.fast = True


class LiveView(Generic[T]):
    """One result on its way. Made by :meth:`OptionalExtra.view`."""

    def __init__(self, extras: OptionalExtra, target: Hashable, show: Callable[[T], object]):
        self._extras, self._target, self._show = extras, target, show
        self._version = 0
        self._over = False
        self._extra: asyncio.Task[None] | None = None

    def offer(self, extra: Callable[[], Awaitable[T]]) -> bool:
        """Start ``extra()`` if that is allowed now, and show its value when it is there.

        Returns whether it was started. Its value is dropped if anything newer was shown meanwhile.
        """
        if self._over or not self._extras.allowed(self._target):
            return False
        self._extra = self._extras._start(self._target, self._run(extra, self._version))
        return True

    def update(self, value: T) -> None:
        """Show a value that is newer than any extra that is still running."""
        if self._over:
            raise RuntimeError("the final value has been shown")
        self._version += 1
        self._show(value)

    async def finish(self, main: Callable[[], Awaitable[T]]) -> T:
        """Return ``await main()``, the call that matters, and show its result as the final value.

        The time it takes decides about later extras. It never waits for an extra: one that still
        runs is cancelled when the result is there, and ends by itself. Extras may still be offered
        while ``main`` is running.
        """
        if self._over:
            raise RuntimeError("this view is finished already")
        began, succeeded = self._extras._clock(), False
        try:
            result = await main()
            succeeded = True
        finally:
            seconds = self._extras._clock() - began
            self._extras._judge(self._target, seconds, succeeded=succeeded)
            self.close()
        self._show(result)
        return result

    def close(self) -> None:
        """Show nothing more. For a result that is given up before ``finish``."""
        self._over = True
        self._version += 1
        if self._extra is not None:
            self._extra.cancel()

    async def _run(self, extra: Callable[[], Awaitable[T]], version: int) -> None:
        try:
            value = await extra()
            if version == self._version:
                self._show(value)
        except Exception as error:
            self._extras._on_error(error)
