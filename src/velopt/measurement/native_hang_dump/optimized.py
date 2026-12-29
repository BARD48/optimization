"""Write the stacks of all threads while an event loop hangs, from a thread that needs no lock.

A watcher written in Python cannot run while compiled code holds the interpreter's global lock, so
the worst stalls are the ones that it does not see. ``faulthandler.dump_traceback_later`` waits in
a native thread and writes the stacks without that lock. The loop arms it again and again; if the
loop does not come back in time, the stacks are written while it hangs.

The interpreter has **one** such timer. Arming it replaces whatever was armed before, and there is
no way to ask what that was. So one object of this class owns it at a time, and nothing else in the
process (a test runner's timeout, a server's own watchdog) may use it meanwhile.
"""

from __future__ import annotations

import asyncio
import faulthandler
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import IO

_owner_lock = threading.Lock()
_owner: object | None = None


@dataclass(frozen=True)
class Gap:
    """One time the loop was away: how long, and the processor time used meanwhile.

    ``seconds`` is from one sign of life to the next, so it includes up to one interval of normal
    running. ``thread_cpu`` is that of the loop's thread, ``process_cpu`` that of all threads.
    """

    seconds: float
    thread_cpu: float
    process_cpu: float
    dumped: bool

    @property
    def kind(self) -> str:
        """``computed`` in the loop's thread, ``kept out`` by another one, ``waited``, or ``mixed``.

        ``kept out``: the other threads were busy; ``waited``: nobody was (sleep, disk, network, a
        lock, or no free processor). Coarse for gaps of few ticks of the processor clock.
        """
        own, everyone = self.thread_cpu / self.seconds, self.process_cpu / self.seconds
        if own >= 0.5:
            return "computed"
        if everyone - own >= 0.5:
            return "kept out"
        return "waited" if everyone < 0.2 else "mixed"


class HangDump:
    """Watches the running event loop and writes all stacks to ``path`` when it hangs.

    A stall longer than ``timeout`` seconds is dumped while it lasts, once; one shorter than
    ``timeout - interval`` never is. ``interval`` is how often the loop arms the timer again; if it
    is ``None`` it follows from the measured cost of arming, so that this stays below ``budget``
    (a share of one processor), and lies between 10 ms and ``timeout / 2``.

    The file is opened for appending. No timer is armed once it holds ``max_bytes`` or this object
    has made ``max_dumps`` dumps, so it grows at most by one dump beyond ``max_bytes``. Gaps are
    still recorded then. A dump holds at most 100 threads of 100 frames each.

    :meth:`start` and :meth:`stop` belong to the loop's thread; ``async with`` calls both. Stop it
    before the loop ends. ``arm`` and ``cancel`` replace the functions of ``faulthandler`` in tests.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        timeout: float = 1.0,
        interval: float | None = None,
        budget: float = 0.001,
        max_dumps: int = 10,
        max_bytes: int = 1 << 20,
        max_gaps: int = 100,
        clock: Callable[[], float] = time.perf_counter,
        thread_clock: Callable[[], float] = time.thread_time,
        process_clock: Callable[[], float] = time.process_time,
        arm: Callable[[float, IO[bytes]], None] | None = None,
        cancel: Callable[[], None] | None = None,
    ) -> None:
        if not 0 < timeout < float("inf") or not 0 < budget < 1:
            raise ValueError("timeout must be positive, budget between 0 and 1")
        if interval is not None and not 0 < interval < timeout:
            raise ValueError("interval must be positive and below timeout")
        if max_dumps < 1 or max_bytes < 1 or max_gaps < 1:
            raise ValueError("max_dumps, max_bytes and max_gaps must be at least 1")
        self._path, self._timeout, self._asked, self._budget = path, timeout, interval, budget
        self._max_dumps, self._max_bytes = max_dumps, max_bytes
        self._clock, self._thread_clock, self._process_clock = clock, thread_clock, process_clock
        self._arm = arm or (
            lambda seconds, file: faulthandler.dump_traceback_later(seconds, file=file)
        )
        self._cancel = cancel or faulthandler.cancel_dump_traceback_later
        self._gaps: deque[Gap] = deque(maxlen=max_gaps)
        self._file: IO[bytes] | None = None
        self._next: asyncio.TimerHandle | None = None
        self._armed = False
        self._size = 0
        self._last = (0.0, 0.0, 0.0)
        self.dumps = 0
        self.interval = interval or 0.0
        #: Seconds that arming the timer once took, measured by :meth:`start`.
        self.arm_cost = 0.0

    @property
    def exhausted(self) -> bool:
        """Whether a limit was reached, so that no further dump will be made."""
        return self.dumps >= self._max_dumps or self._size >= self._max_bytes

    def gaps(self) -> list[Gap]:
        """The latest times the loop was away for ``timeout`` or longer, or a dump was made."""
        return list(self._gaps)

    def start(self) -> None:
        """Begin to watch. ``RuntimeError`` without a running loop or if the timer is taken."""
        global _owner
        loop = asyncio.get_running_loop()
        with _owner_lock:
            if _owner is not None:
                raise RuntimeError("the dump timer of this process already has an owner")
            _owner = self
        try:
            self._file = open(self._path, "ab", buffering=0)  # noqa: SIM115  closed by stop
            self._size = os.fstat(self._file.fileno()).st_size
            self.arm_cost = self._measure()
            cheap = max(0.01, self.arm_cost / self._budget)
            self.interval = self._asked or min(cheap, self._timeout / 2)
            self._last = self._now()
            self._rearm(loop)
        except BaseException:
            self._release()
            raise

    def stop(self) -> list[Gap]:
        """Cancel the timer, close the file and give up the ownership. May be repeated."""
        if self._file is not None:
            self._note()
            self._release()
        return self.gaps()

    def _release(self) -> None:
        global _owner
        if self._next is not None:
            self._next.cancel()
            self._next = None
        try:
            # Before the file is closed: its descriptor may be given to another file.
            self._cancel()
            self._armed = False
        finally:
            if self._file is not None:
                self._file.close()
                self._file = None
            with _owner_lock:
                if _owner is self:
                    _owner = None

    def _measure(self) -> float:
        """The cost of arming and cancelling, with a timer far too long to ever fire."""
        assert self._file is not None
        costs = []
        for _ in range(5):
            start = time.perf_counter()
            self._arm(3600.0, self._file)
            self._cancel()
            costs.append(time.perf_counter() - start)
        return sorted(costs)[2]

    def _now(self) -> tuple[float, float, float]:
        return self._clock(), self._thread_clock(), self._process_clock()

    def _note(self) -> None:
        """What happened since the last sign of life. The timer is cancelled first."""
        assert self._file is not None
        if self._armed:
            self._cancel()  # waits for a dump that is being written
            self._armed = False
        size = os.fstat(self._file.fileno()).st_size
        dumped, self._size = size > self._size, size
        self.dumps += dumped
        now = self._now()
        seconds, thread, process = (b - a for a, b in zip(self._last, now, strict=True))
        self._last = now
        if dumped or seconds >= self._timeout:
            self._gaps.append(Gap(seconds, thread, process, dumped))

    def _rearm(self, loop: asyncio.AbstractEventLoop) -> None:
        assert self._file is not None
        if not self.exhausted:
            self._arm(self._timeout, self._file)
            self._armed = True
        self._next = loop.call_later(self.interval, self._beat, loop)

    def _beat(self, loop: asyncio.AbstractEventLoop) -> None:
        self._note()
        self._rearm(loop)

    async def __aenter__(self) -> HangDump:
        self.start()
        return self

    async def __aexit__(self, *error: object) -> None:
        self.stop()
