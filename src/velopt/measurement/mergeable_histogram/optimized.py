"""A histogram whose percentiles may be computed after adding up the data of many processes.

Percentiles cannot be averaged: the mean of ten p95 values is not the p95 of anything. Counts can
be added. With buckets that grow by a constant factor, every value is off by at most a chosen
relative error, and histograms with the same buckets add up to exactly the one that a single
process would have filled with all the data.
"""

from __future__ import annotations

import math
from array import array
from bisect import bisect_left
from collections.abc import Mapping
from itertools import accumulate
from typing import Any


class Histogram:
    """Counts non-negative numbers in logarithmic buckets of a fixed number.

    A quantile is off by at most ``error`` (relative) for values between ``lowest`` and
    ``highest``. Values up to ``lowest`` share one bucket, so they are off by at most ``lowest``;
    values above ``highest`` are counted, and answered with the exact maximum. ``count``,
    ``minimum`` and ``maximum`` are exact.

    Not safe for threads: give each thread its own and merge them.
    """

    def __init__(self, *, error: float = 0.01, lowest: float = 1e-6, highest: float = 1e5) -> None:
        if not 0 < error < 1:
            raise ValueError("error must be between 0 and 1")
        if not 0 < lowest < highest < math.inf:
            raise ValueError("lowest and highest must be positive and in this order")
        self.error, self.lowest, self.highest = error, lowest, highest
        self._growth = (1 + error) / (1 - error)
        self._scale = 1 / math.log(self._growth)
        self._shift = math.log(lowest) * self._scale
        self._last = math.ceil(math.log(highest) * self._scale - self._shift) + 1
        self._counts = array("Q", bytes(8 * (self._last + 1)))
        self.count = 0
        self.total = 0.0
        self.minimum: float | None = None
        self.maximum: float | None = None

    def add(self, value: float, times: int = 1) -> None:
        """Count ``value``. ``ValueError`` for a negative, infinite or undefined one."""
        if not 0 <= value < math.inf:
            raise ValueError(f"only finite numbers from 0 up can be counted, not {value}")
        if times < 0:
            raise ValueError("times must not be negative")
        if times == 0:
            return
        if value <= self.lowest:
            index = 0
        elif value > self.highest:
            index = self._last
        else:
            index = math.ceil(math.log(value) * self._scale - self._shift)
            index = min(max(index, 1), self._last - 1)  # rounding at either end of the range
        self._counts[index] += times
        self.count += times
        self.total += value * times
        if self.minimum is None or value < self.minimum:
            self.minimum = value
        if self.maximum is None or value > self.maximum:
            self.maximum = value

    def merge(self, *others: Histogram) -> None:
        """Add the counts of ``others``. ``ValueError`` if their buckets are not the same."""
        for other in others:
            if other._shape() != self._shape():
                raise ValueError("histograms with different error or range cannot be merged")
        for other in others:
            self._counts = array("Q", map(int.__add__, self._counts, other._counts))
            self.count += other.count
            self.total += other.total
            if other.minimum is not None and other.maximum is not None:
                low = other.minimum if self.minimum is None else self.minimum
                high = other.maximum if self.maximum is None else self.maximum
                self.minimum, self.maximum = min(low, other.minimum), max(high, other.maximum)

    def quantile(self, share: float) -> float | None:
        """The value that ``share`` of the data does not exceed (nearest rank); None if empty."""
        if not 0 <= share <= 1:
            raise ValueError("share must be between 0 and 1")
        if self.minimum is None or self.maximum is None:
            return None
        rank = max(1, math.ceil(share * self.count - 1e-9))
        index = bisect_left(list(accumulate(self._counts)), rank)
        if index == 0:
            value = self.lowest
        elif index == self._last:
            value = self.maximum
        else:
            # The point of the bucket that is off by the same share at both of its ends.
            value = self.lowest * self._growth**index * 2 / (1 + self._growth)
        return min(max(value, self.minimum), self.maximum)

    @property
    def mean(self) -> float | None:
        return self.total / self.count if self.count else None

    def _shape(self) -> tuple[float, float, float]:
        return self.error, self.lowest, self.highest

    def as_dict(self) -> dict[str, Any]:
        """A small JSON-ready form without the empty buckets, to send to another process."""
        return {
            "error": self.error,
            "lowest": self.lowest,
            "highest": self.highest,
            "total": self.total,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "counts": {str(index): found for index, found in enumerate(self._counts) if found},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Histogram:
        """Read what :meth:`as_dict` wrote. ``ValueError`` for a bucket outside of the range."""
        made = cls(error=data["error"], lowest=data["lowest"], highest=data["highest"])
        for index, found in data["counts"].items():
            if not 0 <= int(index) <= made._last:
                raise ValueError(f"there is no bucket {index}")
            made._counts[int(index)] = found
        made.count, made.total = sum(made._counts), data["total"]
        made.minimum, made.maximum = data["minimum"], data["maximum"]
        return made
