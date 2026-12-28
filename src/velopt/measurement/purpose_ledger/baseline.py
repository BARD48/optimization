"""The usual way: one counter of calls and one of the volume, for the whole program."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager


class CallTotals:
    """What the bill shows: how many calls and how much, not why."""

    def __init__(self) -> None:
        self.calls = self.sent = self.received = 0
        self._lock = threading.Lock()

    @contextmanager
    def call(self, sent: int = 0) -> Iterator[list[int]]:
        """Append sizes of outputs to the list that is yielded."""
        outputs: list[int] = []
        try:
            yield outputs
        finally:
            with self._lock:
                self.calls += 1
                self.sent += sent
                self.received += sum(outputs)
