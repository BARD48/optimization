"""Find out by trial whether a call gives up the interpreter's global lock while it works.

A native function may let other threads run, or it may not: neither its name nor its language tells.
Only then do threads make a batch of such calls faster. So a second thread counts as fast as it
can, first alone and then during the call. If the call keeps the lock, the count stands still.
"""

from __future__ import annotations

import os
import statistics
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

#: Shares of the counting speed. A call that keeps the lock leaves the counter well below the first,
#: because it has to ask for every step; one that gives it up is well above the second even when
#: other programs use the processors.
KEPT, RELEASED = 0.02, 0.1


@dataclass(frozen=True)
class LockRelease:
    """``releases`` is ``None`` when it could not be told; ``reason`` says why.

    ``share`` is the counting thread's speed during the call relative to its speed alone: near 1
    when the lock is free for the whole call, clearly less when only for a part of it.
    """

    releases: bool | None
    share: float | None
    reason: str


class _Counter:
    """A thread that counts and offers the lock after every step."""

    def __init__(self) -> None:
        self.steps = 0
        self._ended = False
        self._running = threading.Event()
        self._thread = threading.Thread(target=self._count, name="lock-probe", daemon=True)

    def _count(self) -> None:
        self._running.set()
        while not self._ended:
            for _ in range(200):
                pass
            self.steps += 1
            time.sleep(0)

    def __enter__(self) -> _Counter:
        self._thread.start()
        self._running.wait()
        return self

    def __exit__(self, *error: object) -> None:
        self._ended = True
        self._thread.join()

    def speed(self, action: Callable[[], object], seconds: float) -> float:
        """Steps a second while ``action`` is repeated for at least ``seconds``."""
        steps, start = self.steps, time.perf_counter()
        action()
        while time.perf_counter() - start < seconds:
            action()
        return (self.steps - steps) / (time.perf_counter() - start)


def _processors() -> int:
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    return os.cpu_count() or 1


def _judged(share: float) -> LockRelease:
    if share >= RELEASED:
        return LockRelease(True, share, f"another thread ran at {share:.0%} of its speed")
    if share <= KEPT:
        return LockRelease(False, share, "another thread stood still during the call")
    reason = f"another thread ran at {share:.0%} of its speed: too little to be sure"
    return LockRelease(None, share, reason)


def releases_lock(
    call: Callable[[], object], *, rounds: int = 9, seconds: float = 0.01
) -> LockRelease:
    """Repeat ``call`` and see whether another thread gets on meanwhile.

    One call should take some milliseconds: choose the input accordingly. Rounds with and without
    the call take turns; if ``rounds`` of them give no clear answer, up to twice as many follow. An
    exception of ``call`` passes through, and the counting thread is ended then too.
    """
    if rounds < 3 or seconds <= 0:
        raise ValueError("at least 3 rounds and a positive length are needed")
    if not getattr(sys, "_is_gil_enabled", lambda: True)():
        return LockRelease(True, None, "this interpreter runs without a global lock")
    if _processors() < 2:
        return LockRelease(None, None, "a second processor is needed to tell")
    shares: list[float] = []
    with _Counter() as counter:
        alone = counter.speed(lambda: time.sleep(seconds), seconds)
        for number in range(1, 3 * rounds + 1):
            during = counter.speed(call, seconds)
            before, alone = alone, counter.speed(lambda: time.sleep(seconds), seconds)
            shares.append(during / max(before, alone, 1.0))
            result = _judged(statistics.median(shares))
            if number >= rounds and result.releases is not None:
                break
    return result
