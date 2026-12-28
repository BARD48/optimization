"""The usual way: a plain thread pool, whose queue takes everything it is given."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Lock
from typing import Any


class PlainExecutor(ThreadPoolExecutor):
    """``ThreadPoolExecutor`` as it is, plus a count of how many jobs waited at most."""

    def __init__(self, max_workers: int) -> None:
        super().__init__(max_workers)
        self.max_workers = max_workers
        self.peak_waiting = 0
        self._pending = 0
        self._count = Lock()

    def submit(self, fn: Callable[..., Any], /, *args: Any, **kwargs: Any) -> Future[Any]:
        with self._count:
            self._pending += 1
            self.peak_waiting = max(self.peak_waiting, self._pending - self.max_workers)
        future = super().submit(fn, *args, **kwargs)
        future.add_done_callback(self._ended)
        return future

    def _ended(self, _: Future[Any]) -> None:
        with self._count:
            self._pending -= 1
