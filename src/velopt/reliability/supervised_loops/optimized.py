"""Background loops that are restarted when they end and that somebody watches.

A bare ``create_task`` for a clean-up or refresh loop works until the first unexpected error. Then
the loop is gone, nobody is told, and the damage shows weeks later. Here every loop has a task of
its own that starts it again after a growing delay, and a separate watcher raises the alarm, also
for a loop that is alive but stuck.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from types import TracebackType


@dataclass(frozen=True)
class LoopState:
    """``failures`` counts the ends in a row, without a good run in between."""

    running: bool
    starts: int
    failures: int
    last_error: str | None
    seconds_since_beat: float


@dataclass
class _Loop:
    name: str
    body: Callable[[], Awaitable[object]]
    silent_after: float | None
    running: bool = False
    starts: int = 0
    failures: int = 0
    last_error: str | None = None
    started_at: float = 0.0
    beat_at: float = 0.0
    alarmed: bool = False


class Supervisor:
    """Runs loops for the length of an ``async with`` block.

    A loop is a coroutine function without arguments that is not expected to return. When it does,
    or raises, it is started again after ``first_delay`` seconds, twice as long after each further
    failure, at most ``max_delay``. A run of at least ``good_run`` seconds starts the count again.

    ``alarm(name, reason)`` is called from a task of its own, once per trouble: when a loop has
    ended ``alarm_after`` times in a row, or when it has not called :meth:`beat` for longer than
    its ``silent_after``. Keep it short; if it raises, it is called again at the next look.

    Belongs to one event loop. A loop that blocks the event loop stops the watcher as well; use a
    check from outside for that, for example ``reliability.heartbeat_file``.
    """

    def __init__(
        self,
        *,
        first_delay: float = 1.0,
        max_delay: float = 60.0,
        good_run: float = 60.0,
        alarm: Callable[[str, str], object] | None = None,
        alarm_after: int = 3,
        watch_every: float = 5.0,
        stop_timeout: float = 10.0,
    ) -> None:
        if not 0 < first_delay <= max_delay or watch_every <= 0 or good_run < 0:
            raise ValueError("delays must be positive and max_delay not below first_delay")
        if alarm_after < 1 or stop_timeout < 0:
            raise ValueError("alarm_after must be at least 1 and stop_timeout not negative")
        self.first_delay = first_delay
        self.max_delay = max_delay
        self.good_run = good_run
        self.alarm = alarm
        self.alarm_after = alarm_after
        self.watch_every = watch_every
        self.stop_timeout = stop_timeout
        self._loops: dict[str, _Loop] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        self._entered = False

    def add(
        self,
        name: str,
        body: Callable[[], Awaitable[object]],
        *,
        silent_after: float | None = None,
    ) -> None:
        """Register a loop. It starts with the block, or at once if the block is entered."""
        if name in self._loops:
            raise ValueError(f"there is already a loop named {name!r}")
        if silent_after is not None and silent_after <= 0:
            raise ValueError("silent_after must be positive")
        entry = self._loops[name] = _Loop(name, body, silent_after)
        if self._entered:
            self._start(self._supervise(entry))

    def beat(self, name: str) -> None:
        """Called by a loop in each round to show that it still gets around."""
        self._loops[name].beat_at = asyncio.get_running_loop().time()

    def states(self) -> dict[str, LoopState]:
        """What to show on a status page. A loop with failures that runs again is recovering."""
        now = asyncio.get_running_loop().time()
        return {
            entry.name: LoopState(
                entry.running,
                entry.starts,
                self._failures(entry, now),
                entry.last_error,
                now - entry.beat_at,
            )
            for entry in self._loops.values()
        }

    async def __aenter__(self) -> Supervisor:
        if self._entered:
            raise RuntimeError("a supervisor is entered only once")
        self._entered = True
        for entry in self._loops.values():
            self._start(self._supervise(entry))
        if self.alarm is not None:
            self._start(self._watch(self.alarm))
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Cancel all loops together and wait for them, at most ``stop_timeout`` seconds."""
        tasks = set(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=self.stop_timeout)

    def _start(self, work: Awaitable[None]) -> None:
        task = asyncio.ensure_future(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _failures(self, entry: _Loop, now: float) -> int:
        recovered = entry.running and now - entry.started_at >= self.good_run
        return 0 if recovered else entry.failures

    async def _supervise(self, entry: _Loop) -> None:
        now = asyncio.get_running_loop().time
        this_task = asyncio.current_task()
        assert this_task is not None
        while True:
            entry.running, entry.starts = True, entry.starts + 1
            entry.started_at = entry.beat_at = now()
            try:
                await entry.body()
                error = "it returned"
            except Exception as caught:
                error = f"{type(caught).__name__}: {caught}"
            except asyncio.CancelledError:
                # Cancelled from outside, or did something the loop waited for get cancelled? The
                # second is an error like any other and must not end the loop for good.
                if this_task.cancelling():
                    entry.running = False
                    raise
                error = "CancelledError"
            entry.failures = self._failures(entry, now()) + 1
            entry.running, entry.last_error = False, error
            if this_task.cancelling():  # the loop swallowed its cancellation
                return
            doubled = self.first_delay * 2.0 ** min(entry.failures - 1, 60)
            await asyncio.sleep(min(self.max_delay, doubled))

    async def _watch(self, alarm: Callable[[str, str], object]) -> None:
        while True:
            await asyncio.sleep(self.watch_every)
            now = asyncio.get_running_loop().time()
            for entry in list(self._loops.values()):
                reason = self._trouble(entry, now)
                if reason is None:
                    entry.alarmed = False
                elif not entry.alarmed:
                    try:
                        alarm(entry.name, reason)
                        entry.alarmed = True
                    except Exception as error:  # told again at the next look
                        entry.last_error = f"the alarm failed: {error!r}; {reason}"

    def _trouble(self, entry: _Loop, now: float) -> str | None:
        failures = self._failures(entry, now)
        if failures >= self.alarm_after:
            return f"ended {failures} times in a row, last: {entry.last_error}"
        silence = now - entry.beat_at
        if entry.running and entry.silent_after is not None and silence > entry.silent_after:
            return f"silent for {silence:.0f} s"
        return None
