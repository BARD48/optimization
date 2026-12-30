"""The usual way: a pool that lends connections and takes them back as they are."""

from __future__ import annotations

import queue
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager


class TrustingPool:
    """Every user is expected to clean up. One that forgets surprises the next."""

    def __init__(self, connect: Callable[[], sqlite3.Connection], size: int) -> None:
        self._idle: queue.LifoQueue[sqlite3.Connection] = queue.LifoQueue()
        for _ in range(size):
            self._idle.put(connect())
        self.discarded = 0

    @contextmanager
    def connection(self, timeout: float | None = None) -> Iterator[sqlite3.Connection]:
        connection = self._idle.get(timeout=timeout)
        try:
            yield connection
        finally:
            self._idle.put(connection)

    def close(self) -> None:
        while not self._idle.empty():
            self._idle.get().close()
