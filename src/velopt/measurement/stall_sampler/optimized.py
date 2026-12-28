"""Name the code that blocks an event loop, from outside the loop, while it blocks.

A late callback proves that the loop stood still, but it runs only after the stall is over, when the
guilty function has returned. A second thread is not held up: it notices that the loop's sign of
life is overdue, and looks at the stack of the loop's thread at that moment.
"""

from __future__ import annotations

import asyncio
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from types import FrameType


@dataclass(frozen=True)
class StallSite:
    """A stack seen while the loop stood still, innermost call first, and for how long."""

    stack: tuple[str, ...]
    seconds: float
    samples: int

    @property
    def where(self) -> str:
        return self.stack[0] if self.stack else "unknown"


def _names(frame: FrameType | None, depth: int) -> tuple[str, ...]:
    names: list[str] = []
    while frame is not None and len(names) < depth:
        names.append(f"{frame.f_code.co_name} ({frame.f_code.co_filename}:{frame.f_lineno})")
        frame = frame.f_back
    return tuple(names)


class StallSampler:
    """Watches one event loop from a thread of its own.

    The loop gives a sign of life every ``interval`` seconds. If one is more than ``threshold``
    seconds overdue, the watcher takes the stack of the loop's thread every ``interval`` until the
    loop moves again, and adds the time since its last look to that stack. While the loop is
    healthy no stack is taken.

    Use it as ``async with StallSampler() as sampler:`` or call :meth:`start` in the running loop
    and :meth:`stop` in the same loop later. :meth:`report` may be called from any thread.
    """

    def __init__(
        self,
        *,
        threshold: float = 0.1,
        interval: float = 0.02,
        depth: int = 12,
        max_sites: int = 200,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        if threshold <= 0 or interval <= 0:
            raise ValueError("threshold and interval must be positive")
        if depth < 1 or max_sites < 1:
            raise ValueError("depth and max_sites must be at least 1")
        self._threshold, self._interval = threshold, interval
        self._depth, self._max_sites, self._clock = depth, max_sites, clock
        self._due = 0.0
        self._counted_to = 0.0
        self._thread_id = 0
        self._found: dict[tuple[str, ...], tuple[float, int]] = {}
        self._lock = threading.Lock()
        self._ended = threading.Event()
        self._watcher: threading.Thread | None = None
        self._next: asyncio.TimerHandle | None = None

    def start(self) -> None:
        """Begin to watch the running loop. ``RuntimeError`` without one, or if it runs."""
        if self._watcher is not None:
            raise RuntimeError("the sampler is already running")
        loop = asyncio.get_running_loop()
        self._thread_id = threading.get_ident()
        self._ended.clear()
        self._beat(loop)
        self._watcher = threading.Thread(target=self._watch, name="stall-sampler", daemon=True)
        self._watcher.start()

    def stop(self) -> list[StallSite]:
        """End the watcher and the signs of life, and return the report. May be repeated."""
        if self._next is not None:
            self._next.cancel()
            self._next = None
        if self._watcher is not None:
            self._ended.set()
            self._watcher.join()
            self._watcher = None
        return self.report()

    def report(self) -> list[StallSite]:
        """The stacks seen so far, the one that held the loop longest first."""
        with self._lock:
            sites = [StallSite(stack, *weight) for stack, weight in self._found.items()]
        return sorted(sites, key=lambda site: -site.seconds)

    def _beat(self, loop: asyncio.AbstractEventLoop) -> None:
        self._due = self._clock() + self._interval
        self._next = loop.call_later(self._interval, self._beat, loop)

    def _watch(self) -> None:
        while not self._ended.wait(self._interval):
            self._look()

    def _look(self) -> None:
        due, now = self._due, self._clock()
        if now - due <= self._threshold:
            return
        stack = _names(sys._current_frames().get(self._thread_id), self._depth)
        # The first look of a stall stands for the time since the sign of life was due.
        seconds = now - max(due, self._counted_to)
        self._counted_to = now
        with self._lock:
            if stack not in self._found and len(self._found) >= self._max_sites:
                stack = ("other",)
            held, samples = self._found.get(stack, (0.0, 0))
            self._found[stack] = (held + seconds, samples + 1)

    async def __aenter__(self) -> StallSampler:
        self.start()
        return self

    async def __aexit__(self, *error: object) -> None:
        self.stop()
