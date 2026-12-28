"""Sample a figure for months in the same few kilobytes.

A sampler that appends to a list is a small leak that watches for leaks. Here every level of detail
is a ring of fixed length: the newest samples as they were, and behind them groups of samples of
which only the lowest, the highest and the mean are left. Peaks survive the folding, which a plain
average would lose.
"""

from __future__ import annotations

import threading
import time
from array import array
from collections.abc import Callable, Iterator
from dataclasses import dataclass


@dataclass(frozen=True)
class FoldedSample:
    """``count`` samples that were taken from the moment ``at`` on."""

    at: float
    low: float
    high: float
    total: float
    count: int

    @property
    def mean(self) -> float:
        return self.total / self.count


#: at, low, high, total and count of a row; plain, because one is made for every sample.
_Row = tuple[float, float, float, float, int]


def _joined(first: _Row, second: _Row) -> _Row:
    return (
        first[0],
        min(first[1], second[1]),
        max(first[2], second[2]),
        first[3] + second[3],
        first[4] + second[4],
    )


class _Ring:
    """The newest ``capacity`` rows, in typed arrays that are allocated once."""

    def __init__(self, capacity: int) -> None:
        self.capacity, self.written = capacity, 0
        self.at, self.low, self.high, self.total = (
            array("d", bytes(8 * capacity)) for _ in range(4)
        )
        self.count = array("Q", bytes(8 * capacity))

    def push(self, row: _Row) -> None:
        place = self.written % self.capacity
        self.at[place], self.low[place], self.high[place], self.total[place], self.count[place] = (
            row
        )
        self.written += 1

    def rows(self) -> Iterator[FoldedSample]:
        for number in range(max(0, self.written - self.capacity), self.written):
            at = number % self.capacity
            yield FoldedSample(
                self.at[at], self.low[at], self.high[at], self.total[at], self.count[at]
            )


class RingSampler:
    """Calls ``read`` every ``interval`` seconds from a thread of its own.

    Level 0 keeps the newest ``capacity`` samples. Each further one of the ``levels`` keeps
    ``capacity`` groups of ``fold`` rows of the level before. ``read`` may return ``None`` for "not
    known"; that, ``nan`` and an exception are counted in ``missed``, and sampling goes on.

    Use it as a context manager, or with :meth:`start` and :meth:`stop`. Without the thread, call
    :meth:`sample` or :meth:`add` yourself. All methods are safe for threads.
    """

    def __init__(
        self,
        read: Callable[[], float | None],
        *,
        interval: float = 1.0,
        capacity: int = 600,
        fold: int = 20,
        levels: int = 3,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if interval <= 0 or capacity < 1 or fold < 2 or levels < 1:
            raise ValueError("interval must be positive, capacity and levels at least 1, fold 2")
        self._read, self._interval, self._fold, self._clock = read, interval, fold, clock
        self._rings = [_Ring(capacity) for _ in range(levels)]
        #: The group of each level that is still being filled, and from how many rows.
        self._open: list[tuple[_Row | None, int]] = [(None, 0)] * levels
        self.missed = 0
        self._lock = threading.Lock()
        self._ended = threading.Event()
        self._thread: threading.Thread | None = None

    def sample(self) -> None:
        """Take one sample now."""
        try:
            value = self._read()
        except Exception:
            value = None
        if value is None or value != value:
            with self._lock:
                self.missed += 1
        else:
            self.add(self._clock(), value)

    def add(self, at: float, value: float) -> None:
        """Store a sample that was taken elsewhere, in the order of time."""
        with self._lock:
            row: _Row = (at, value, value, value, 1)
            self._rings[0].push(row)
            for level in range(1, len(self._rings)):
                group, parts = self._open[level]
                row = row if group is None else _joined(group, row)
                if parts + 1 < self._fold:
                    self._open[level] = (row, parts + 1)
                    return
                self._open[level] = (None, 0)
                self._rings[level].push(row)

    def recent(self) -> list[tuple[float, float]]:
        """(time, value) of the newest samples, oldest first."""
        return [(row.at, row.low) for row in self.history(0)]

    def history(self, level: int) -> list[FoldedSample]:
        """The rows of a level, oldest first. The last one may be a group that is not yet full."""
        with self._lock:
            rows = list(self._rings[level].rows())
            waiting: _Row | None = None
            for number in range(level, 0, -1):  # what waits in the finer levels is newer
                group = self._open[number][0]
                if group is not None:
                    waiting = group if waiting is None else _joined(waiting, group)
        return rows if waiting is None else [*rows, FoldedSample(*waiting)]

    def start(self) -> None:
        if self._thread is not None:
            raise RuntimeError("the sampler is already running")
        self._ended.clear()
        self._thread = threading.Thread(target=self._run, name="ring-sampler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """End the thread, at most one ``read`` later. The samples stay. May be repeated."""
        if self._thread is not None:
            self._ended.set()
            self._thread.join()
            self._thread = None

    def _run(self) -> None:
        due = time.monotonic()
        while not self._ended.is_set():
            self.sample()
            now = time.monotonic()
            due = max(due + self._interval, now)  # a slow read delays, it does not cause a burst
            self._ended.wait(due - now)

    def __enter__(self) -> RingSampler:
        self.start()
        return self

    def __exit__(self, *error: object) -> None:
        self.stop()
