"""An orderly stop: not ready, let traffic drain, finish what runs, close step by step.

Whoever stops the process (a service manager, a container runtime) waits for a fixed time and then
kills it. All phases therefore share one budget that starts with the first signal. Every closing
step has its own limit and its own fate: one that fails or hangs does not take the others with it.
"""

from __future__ import annotations

import asyncio
import signal
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass


class Stopping(Exception):
    """The service takes no new work any more."""


@dataclass(frozen=True)
class StepReport:
    """``outcome``: ``done``, ``failed``, ``timed out``, ``interrupted`` or ``skipped``."""

    name: str
    outcome: str
    seconds: float
    error: BaseException | None = None


@dataclass(frozen=True)
class ShutdownReport:
    """What became of each step; ``abandoned`` is how much running work had to be cancelled."""

    steps: tuple[StepReport, ...]
    abandoned: int
    seconds: float

    @property
    def clean(self) -> bool:
        return self.abandoned == 0 and all(step.outcome == "done" for step in self.steps)


@dataclass(frozen=True)
class _Step:
    name: str
    close: Callable[[], Awaitable[object]]
    timeout: float


class Shutdown:
    """The stop of one service, from the first signal to the last closed resource.

    ``budget`` is the time for everything; choose it a little shorter than the time after which
    the process is killed. For ``drain_delay`` seconds after the first signal ``ready`` is already
    false but work is still accepted, so that load balancers can notice.

    Belongs to one event loop and is not safe to use from other threads; :meth:`listen` brings
    signals to the loop.
    """

    def __init__(self, budget: float = 25.0, *, drain_delay: float = 0.0) -> None:
        if budget <= 0 or not 0 <= drain_delay < budget:
            raise ValueError("budget must be positive and longer than drain_delay")
        self.budget = budget
        self.drain_delay = drain_delay
        self._steps: list[_Step] = []
        self._working: dict[object, asyncio.Task[object] | None] = {}
        self._idle = asyncio.Event()
        self._idle.set()
        self._requested = asyncio.Event()
        self._hurry = asyncio.Event()
        self._deadline = 0.0
        self._accepting = True
        self._ran = False

    @property
    def ready(self) -> bool:
        """What the readiness probe should answer."""
        return not self._requested.is_set()

    def add(self, name: str, close: Callable[[], Awaitable[object]], *, timeout: float) -> None:
        """Add a closing step. Steps run one after the other, in the order they were added.

        All limits together must fit into the budget, so no step can use up the time of a later
        one; ``ValueError`` otherwise.
        """
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        promised = self.drain_delay + timeout + sum(step.timeout for step in self._steps)
        if promised > self.budget:
            raise ValueError(f"{name}: {promised} s are promised, the budget is {self.budget} s")
        self._steps.append(_Step(name, close, timeout))

    @contextmanager
    def work(self) -> Iterator[None]:
        """Mark the current task as busy with something worth finishing.

        Raises :class:`Stopping` when no new work is accepted. Work that is still running when its
        time is over is cancelled.
        """
        if not self._accepting:
            raise Stopping("the service is stopping")
        mark = object()
        self._working[mark] = asyncio.current_task()
        self._idle.clear()
        try:
            yield
        finally:
            del self._working[mark]
            if not self._working:
                self._idle.set()

    def request(self) -> None:
        """Ask for the stop. A second request means "at once": all waiting ends."""
        if self._requested.is_set():
            self._hurry.set()
            return
        self._deadline = asyncio.get_running_loop().time() + self.budget
        self._requested.set()

    @contextmanager
    def listen(self, *signals: signal.Signals) -> Iterator[None]:
        """Turn signals (default: ``SIGTERM`` and ``SIGINT``) into requests inside the block.

        Only possible in the main thread. The former handlers come back at the end.
        """
        loop = asyncio.get_running_loop()

        def handler(number: int, frame: object) -> None:
            loop.call_soon_threadsafe(self.request)

        before = {
            number: signal.signal(number, handler)
            for number in signals or (signal.SIGTERM, signal.SIGINT)
        }
        try:
            yield
        finally:
            for number, old in before.items():
                signal.signal(number, signal.SIG_DFL if old is None else old)

    async def wait(self) -> None:
        """Return when the stop has been requested."""
        await self._requested.wait()

    async def run(self) -> ShutdownReport:
        """Go through all phases and report. Requests the stop itself if nobody did.

        Returns within the budget even if steps hang, and never raises a step's error.
        """
        if self._ran:
            raise RuntimeError("a shutdown runs only once")
        self._ran = True
        if self.ready:
            self.request()
        now = asyncio.get_running_loop().time
        await self._ends(self._hurry.wait(), self.drain_delay)
        self._accepting = False
        reserved = sum(step.timeout for step in self._steps)
        abandoned = await self._finish(self._deadline - now() - reserved)
        reports = [await self._close(step) for step in self._steps]
        return ShutdownReport(tuple(reports), abandoned, now() - self._deadline + self.budget)

    async def _ends(self, waiting: Awaitable[object], seconds: float) -> bool:
        """Whether ``waiting`` ended before the time was over or a second request came."""
        task = asyncio.ensure_future(waiting)
        hurry = asyncio.ensure_future(self._hurry.wait())
        try:
            if seconds > 0:
                await asyncio.wait(
                    {task, hurry}, timeout=seconds, return_when=asyncio.FIRST_COMPLETED
                )
            return task.done()
        finally:
            hurry.cancel()
            if not task.done():
                task.cancel()
                task.add_done_callback(_take_error)

    async def _finish(self, seconds: float) -> int:
        """Wait for running work, then cancel it. A small part of the time is for the clean-up."""
        if self._idle.is_set():
            return 0
        clean_up = min(1.0, max(0.0, seconds) / 10)
        await self._ends(self._idle.wait(), seconds - clean_up)
        left = {task for task in self._working.values() if task is not None}
        for task in left:
            task.cancel()
        if left:
            await asyncio.wait(left, timeout=clean_up)
        return len(left)

    async def _close(self, step: _Step) -> StepReport:
        now = asyncio.get_running_loop().time
        start = now()
        limit = min(step.timeout, self._deadline - start)
        if self._hurry.is_set() or limit <= 0:
            return StepReport(step.name, "skipped", 0.0)

        async def call() -> None:  # a step that already fails when it is called has failed too
            await step.close()

        task = asyncio.ensure_future(call())
        outcome = "done"
        error: BaseException | None = None
        if not await self._ends(task, limit):
            await asyncio.sleep(0)  # the step sees its cancellation before the next one begins
            outcome = "interrupted" if self._hurry.is_set() else "timed out"
        elif task.cancelled():
            outcome, error = "failed", asyncio.CancelledError()
        elif task.exception() is not None:
            outcome, error = "failed", task.exception()
        return StepReport(step.name, outcome, now() - start, error)


def _take_error(task: asyncio.Future[object]) -> None:
    """Look at the result of a task nobody waits for, so that asyncio does not complain."""
    if not task.cancelled():
        task.exception()
