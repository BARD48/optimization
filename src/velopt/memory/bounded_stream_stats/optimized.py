"""Count, mean, variance, extremes and largest values of numbers that are seen only once.

The variance follows Welford's method: it carries the mean and the sum of squared distances from
it. Adding up squares and subtracting at the end looks simpler, but loses all digits when the
values are large and close together.
"""

from __future__ import annotations

import heapq
from collections.abc import Iterable
from math import isfinite, sqrt


class RunningStats:
    """The summary so far. A figure that is not defined yet is ``None``, never zero.

    ``top`` is how many of the largest values to keep. Partial results of several streams or
    workers can be combined with :meth:`merge`. One instance belongs to one thread.
    """

    __slots__ = ("_largest", "_mean", "_squares", "_top", "count", "maximum", "minimum")

    def __init__(self, values: Iterable[float] = (), *, top: int = 0) -> None:
        if top < 0:
            raise ValueError("top must not be negative")
        self.count = 0
        self.minimum: float | None = None
        self.maximum: float | None = None
        self._mean = 0.0
        self._squares = 0.0  # sum of squared distances from the mean
        self._top = top
        self._largest: list[float] = []  # a heap with the smallest of them first
        self.extend(values)

    def add(self, value: float) -> None:
        """Take one value. NaN and infinities raise ``ValueError``: they would spoil the rest."""
        if not isfinite(value):
            raise ValueError(f"value {self.count + 1} is {value}, not a finite number")
        self.count += 1
        distance = value - self._mean
        self._mean += distance / self.count
        self._squares += distance * (value - self._mean)
        if self.minimum is None or value < self.minimum:
            self.minimum = value
        if self.maximum is None or value > self.maximum:
            self.maximum = value
        if self._top:
            self._remember(value)

    def _remember(self, value: float) -> None:
        if len(self._largest) < self._top:
            heapq.heappush(self._largest, value)
        elif value > self._largest[0]:
            heapq.heapreplace(self._largest, value)

    def extend(self, values: Iterable[float]) -> None:
        """Take all values of an iterable. After an error, those before the bad one are counted."""
        for value in values:
            self.add(value)

    @property
    def mean(self) -> float | None:
        return self._mean if self.count else None

    @property
    def variance(self) -> float | None:
        """The sample variance, as ``statistics.variance``; needs two values."""
        return self._squares / (self.count - 1) if self.count > 1 else None

    @property
    def deviation(self) -> float | None:
        """The sample standard deviation, as ``statistics.stdev``."""
        return None if self.variance is None else sqrt(self.variance)

    def largest(self) -> list[float]:
        """The ``top`` largest values, largest first, duplicates included."""
        return sorted(self._largest, reverse=True)

    def merge(self, other: RunningStats) -> RunningStats:
        """Return the summary of both streams together; neither one is changed.

        The result keeps the smaller ``top`` of the two: beyond that one side lacks the values.
        """
        both = RunningStats(top=min(self._top, other._top))
        both.count = self.count + other.count
        if both.count:
            distance = other._mean - self._mean
            both._mean = self._mean + distance * other.count / both.count
            both._squares = (
                self._squares
                + other._squares
                + distance * distance * self.count * other.count / both.count
            )
        lows = [s.minimum for s in (self, other) if s.minimum is not None]
        highs = [s.maximum for s in (self, other) if s.maximum is not None]
        both.minimum, both.maximum = min(lows, default=None), max(highs, default=None)
        both._largest = sorted(heapq.nlargest(both._top, self._largest + other._largest))
        return both
