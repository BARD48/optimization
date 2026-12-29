"""The usual way: a fixed quota for each shape of address."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable

from velopt.concurrency.distinct_yield.optimized import YieldVerdict, _shape


class FixedQuota:
    """The same two methods; at most ``per_shape`` items of a shape, whatever they hold."""

    def __init__(self, per_shape: int, *, shape: Callable[[str], str] = _shape) -> None:
        if per_shape < 1:
            raise ValueError("per_shape must be at least 1")
        self._per_shape, self._shape = per_shape, shape
        self._admitted: Counter[str] = Counter()

    def admit(self, address: str) -> YieldVerdict:
        shape = self._shape(address)
        allowed = self._admitted[shape] < self._per_shape
        self._admitted[shape] += allowed
        return YieldVerdict(allowed, shape)

    def record(self, verdict: YieldVerdict, content: bytes) -> bool:
        return True
