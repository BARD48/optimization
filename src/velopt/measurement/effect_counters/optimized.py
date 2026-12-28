"""Make a benchmark fail when it did not do the work that it claims to measure.

An empty index, a switched-off step or a reply from a cache makes a run fast and wrong, and the
clock cannot tell. So the code under test counts what it does, and the run states what it expects:
so many calls, rows, bytes, cache misses. A run that does not keep to that is an error, not a
result.
"""

from __future__ import annotations

import functools
import threading
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")

#: An exact number, or the least and the most, where ``None`` leaves a side open.
Expected = int | tuple[int | None, int | None]


class WorkMissing(AssertionError):
    """The run did other work than it declared, so its figures mean nothing."""


class WorkCounter:
    """Named counts that only grow. Safe for threads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: dict[str, int] = {}

    def add(self, name: str, amount: int = 1) -> None:
        if amount < 0:
            raise ValueError("work cannot be taken back: amount must not be negative")
        with self._lock:
            self._counts[name] = self._counts.get(name, 0) + amount

    def counts(self) -> dict[str, int]:
        with self._lock:
            return dict(self._counts)

    def counting(
        self, name: str, function: Callable[P, R], amount: Callable[[R], int] | None = None
    ) -> Callable[P, R]:
        """``function`` that adds 1 for each call that returned, or ``amount(result)``."""

        @functools.wraps(function)
        def counted(*args: P.args, **kwargs: P.kwargs) -> R:
            result = function(*args, **kwargs)
            self.add(name, 1 if amount is None else amount(result))
            return result

        return counted


def _limits(name: str, expected: Expected) -> tuple[int, int | None]:
    low, high = expected if isinstance(expected, tuple) else (expected, expected)
    low = 0 if low is None else low
    if low < 0 or (high is not None and high < low):
        raise ValueError(f"{name}: {expected} is not a possible amount of work")
    return low, high


def _complaints(done: Mapping[str, int], limits: Mapping[str, tuple[int, int | None]]) -> list[str]:
    complaints = []
    for name, (low, high) in limits.items():
        found = done.get(name, 0)
        if found < low or (high is not None and found > high):
            if low == high:
                wanted = f"{low}"
            elif high is None:
                wanted = f"at least {low}"
            else:
                wanted = f"{low} to {high}"
            complaints.append(f"{name}: {found}, expected {wanted}")
    return complaints


@contextmanager
def require_work(counter: WorkCounter, /, **expected: Expected) -> Iterator[None]:
    """Raise :class:`WorkMissing` unless the block adds the expected amounts to ``counter``.

    ``require_work(counter, queries=100, rows=(1, None))``: exactly 100 queries and at least one
    row. Only what is added inside the block counts. A name that was never counted is 0. An
    exception of the block itself passes through.
    """
    if not expected:
        raise ValueError("say what work is expected, or nothing is checked")
    limits = {name: _limits(name, amount) for name, amount in expected.items()}
    before = counter.counts()
    yield
    after = counter.counts()
    done = {name: after.get(name, 0) - before.get(name, 0) for name in limits}
    complaints = _complaints(done, limits)
    if complaints:
        raise WorkMissing("; ".join(complaints))
