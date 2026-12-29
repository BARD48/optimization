"""The usual way: a Python thread that looks at the loop's stack when the loop is overdue.

It names the culprit of every stall during which Python can switch threads. While compiled code
keeps the interpreter's lock, this thread stands still too.
"""

from __future__ import annotations

import asyncio
import sys
import threading
import time
from types import FrameType


def _names(frame: FrameType | None) -> tuple[str, ...]:
    names: list[str] = []
    while frame is not None and len(names) < 20:
        names.append(frame.f_code.co_name)
        frame = frame.f_back
    return tuple(names)


class WatcherThread:
    """Notes the function names on the loop's stack whenever the loop is late by ``timeout``.

    ``seen`` holds, for each look, its moment (``time.perf_counter``) and the names.
    """

    def __init__(self, timeout: float = 0.1, interval: float = 0.02) -> None:
        self.timeout, self.interval = timeout, interval
        self.seen: list[tuple[float, tuple[str, ...]]] = []
        self._beaten = 0.0
        self._ended = threading.Event()
        self._thread: threading.Thread | None = None
        self._next: asyncio.TimerHandle | None = None

    def _beat(self) -> None:
        self._beaten = time.perf_counter()
        self._next = asyncio.get_running_loop().call_later(self.interval, self._beat)

    def _watch(self, loop_thread: int) -> None:
        while not self._ended.wait(self.interval):
            if time.perf_counter() - self._beaten > self.timeout and len(self.seen) < 100:
                names = _names(sys._current_frames().get(loop_thread))
                self.seen.append((time.perf_counter(), names))

    async def __aenter__(self) -> WatcherThread:
        self._ended.clear()
        self._beat()
        self._thread = threading.Thread(
            target=self._watch, args=(threading.get_ident(),), name="watcher", daemon=True
        )
        self._thread.start()
        return self

    async def __aexit__(self, *error: object) -> None:
        if self._next is not None:
            self._next.cancel()
        self._ended.set()
        if self._thread is not None:
            self._thread.join()
