"""Pay for one-off initialisation before the first real caller does.

A process that only just started has not yet loaded its modules, opened its connections or filled
its tables. If it reports ready at once, the first real request pays for that. Here one
representative operation on a dummy input runs first, and only its success makes the process ready.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class WarmupState:
    """``reason`` says why the process is not ready. ``seconds`` is the duration of the last
    finished attempt; keep it apart from the figures of requests."""

    ready: bool
    reason: str
    attempts: int
    seconds: float | None


class _Attempt:
    def __init__(self, started: float) -> None:
        self.started = started
        self.done = threading.Event()


class Warmup:
    """Runs ``operation`` once per process, with a time limit, and again after a failure.

    ``operation`` takes no argument and must have no effect outside the process: use a dummy
    input, write nothing, send nothing that counts. It runs in a thread of its own. An attempt
    that exceeds ``timeout`` seconds makes the process not ready; the thread cannot be stopped,
    so no second attempt starts while it runs, and if it ends well after all, the process is warm
    and ready. After a failure the next attempt starts at the earliest ``retry_after`` seconds
    later, when :meth:`state` or :meth:`wait` is asked. Thread-safe. After a ``fork`` the child
    warms up again.
    """

    def __init__(
        self,
        operation: Callable[[], object],
        *,
        timeout: float = 30.0,
        retry_after: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not timeout > 0 or retry_after < 0:
            raise ValueError("timeout must be positive and retry_after not negative")
        self._operation = operation
        self.timeout = timeout
        self.retry_after = retry_after
        self._clock = clock
        self._reset()

    def _reset(self) -> None:
        self._pid = os.getpid()
        self._lock = threading.Lock()
        self._running: _Attempt | None = None
        self._ready = False
        self._reason = "warm-up has not started"
        self._attempts = 0
        self._seconds: float | None = None
        self._failed_at: float | None = None

    def state(self) -> WarmupState:
        """For the readiness probe: returns at once, and starts an attempt if one is due."""
        if self._pid != os.getpid():
            self._reset()
        with self._lock:
            self._start_if_due()
            reason = self._reason
            running = self._running
            if not self._ready and running is not None:
                if self._clock() - running.started >= self.timeout:
                    reason = f"warm-up still runs after {self.timeout:g} s"
                else:
                    reason = "warm-up is running"
            return WarmupState(
                self._ready, "" if self._ready else reason, self._attempts, self._seconds
            )

    def wait(self) -> WarmupState:
        """Start an attempt if one is due, wait for it at most ``timeout`` seconds, report."""
        self.state()
        running = self._running
        if running is not None:
            running.done.wait(self.timeout)
        return self.state()

    def _start_if_due(self) -> None:
        if self._ready or self._running is not None:
            return
        if self._failed_at is not None and self._clock() - self._failed_at < self.retry_after:
            return
        attempt = self._running = _Attempt(self._clock())
        self._attempts += 1
        threading.Thread(target=self._run, args=(attempt,), daemon=True, name="warmup").start()

    def _run(self, attempt: _Attempt) -> None:
        problem = "the operation was interrupted"
        try:
            try:
                self._operation()
                problem = ""
            except Exception as error:
                problem = f"{type(error).__name__}: {error}"
        finally:
            with self._lock:
                now = self._clock()
                self._seconds = now - attempt.started
                self._ready = not problem
                self._reason = problem
                self._failed_at = now if problem else None
                self._running = None
            attempt.done.set()
