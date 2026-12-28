"""A bounded buffer between a service and the collector of its metrics, traces or log records.

Telemetry must never harm what it describes. Adding an item is an append under a lock; a thread
sends batches. When the collector is slow or dead the buffer fills, new items are dropped and
counted, and the stop of the service takes no longer than it was told to.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from types import TracebackType
from typing import Generic, TypeVar

T = TypeVar("T")


class TelemetryBuffer(Generic[T]):
    """Collects items and hands them, in order and in batches, to ``send`` on its own thread.

    ``send`` gets a list of at most ``batch`` items, as soon as that many are there or ``interval``
    seconds have passed. An exception it raises loses that batch, is counted in ``failed`` and kept
    in ``last_error``. Give ``send`` a time limit of its own: nothing can interrupt a thread.

    At any time ``sent``, ``failed`` and ``dropped`` say what became of the items.

    All methods can be called from any thread, ``add`` also from signal handlers. The thread does
    not survive a fork: make the buffer in the process that uses it.
    """

    def __init__(
        self,
        send: Callable[[list[T]], object],
        *,
        capacity: int = 10_000,
        batch: int = 500,
        interval: float = 1.0,
    ) -> None:
        if not 1 <= batch <= capacity:
            raise ValueError("batch must be at least 1 and at most the capacity")
        if interval <= 0:
            raise ValueError("interval must be positive")
        self.capacity = capacity
        self.batch = batch
        self.interval = interval
        self.sent = 0
        self.failed = 0
        self.dropped = 0
        self.last_error: Exception | None = None
        self._send = send
        self._items: deque[T] = deque()
        self._accepted = 0
        self._handed_over = 0
        self._flush_until = 0
        self._deadline: float | None = None
        # Reentrant: a signal handler or finaliser that adds an item may interrupt an add.
        lock = threading.RLock()
        self._work = threading.Condition(lock)
        self._progress = threading.Condition(lock)
        self._thread = threading.Thread(target=self._run, name="telemetry", daemon=True)
        self._thread.start()

    @property
    def waiting(self) -> int:
        return len(self._items)

    def add(self, item: T) -> bool:
        """Keep the item for sending; ``False`` if it was dropped. Never waits for the collector."""
        with self._work:
            if self._deadline is not None or len(self._items) >= self.capacity:
                self.dropped += 1
                return False
            self._items.append(item)
            self._accepted += 1
            if len(self._items) == self.batch:
                self._work.notify()
            return True

    def flush(self, timeout: float) -> bool:
        """Send now. Whether all items added before were handed to ``send`` within ``timeout``."""
        with self._work:
            target = self._accepted
            self._flush_until = max(self._flush_until, target)
            self._work.notify()
            return self._progress.wait_for(lambda: self._handed_over >= target, timeout)

    def close(self, timeout: float = 2.0) -> bool:
        """Send what is left for at most ``timeout`` seconds, then drop the rest.

        Returns whether everything was handed to ``send``. If ``send`` hangs, its thread ends as
        soon as ``send`` returns; it does not keep the process alive. Harmless when repeated.
        """
        with self._work:
            if self._deadline is None:
                self._deadline = time.monotonic() + timeout
            self._work.notify()
        self._thread.join(timeout)
        with self._work:
            self.dropped += len(self._items)
            self._items.clear()
            return self._handed_over == self._accepted

    def __enter__(self) -> TelemetryBuffer[T]:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()

    def _due(self) -> bool:
        return (
            self._deadline is not None
            or self._flush_until > self._handed_over
            or len(self._items) >= self.batch
        )

    def _run(self) -> None:
        while True:
            with self._work:
                self._work.wait_for(self._due, self.interval)
                over = self._deadline is not None and time.monotonic() >= self._deadline
                if self._deadline is not None and (over or not self._items):
                    return
                items = [self._items.popleft() for _ in range(min(self.batch, len(self._items)))]
            if not items:
                continue
            error: Exception | None = None
            try:
                self._send(items)
            except Exception as caught:
                error = caught
            with self._work:
                if error is None:
                    self.sent += len(items)
                else:
                    self.failed += len(items)
                    self.last_error = error
                self._handed_over += len(items)
                self._progress.notify_all()
