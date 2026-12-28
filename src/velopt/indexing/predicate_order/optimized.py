"""Conditions joined by "and", asked in the order that rejects most for the least time.

If tests are independent, the best order is by cost divided by rejection rate: a test pays for
itself by the later tests it saves. Both are measured on real items, not guessed.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterable, Sequence
from typing import Any, Generic, TypeVar

T = TypeVar("T")

_WARM_UP = 16  # items on which every predicate is measured before the first order is trusted
_MEMORY = 256  # samples after which old measurements begin to count half


def _by_worth(costs: Sequence[float], rejected: Sequence[float]) -> list[int]:
    """Places ordered by cost per rejection; those that never rejected last, ties as given."""
    worth = [
        cost / count if count else math.inf for cost, count in zip(costs, rejected, strict=True)
    ]
    return sorted(range(len(worth)), key=worth.__getitem__)


def _measure(
    predicate: Callable[[T], Any], item: T, clock: Callable[[], float]
) -> tuple[bool, float]:
    start = clock()
    passed = bool(predicate(item))
    return passed, max(0.0, clock() - start)


def cheapest_first(
    predicates: Iterable[Callable[[T], Any]],
    sample: Iterable[T],
    *,
    clock: Callable[[], float] = time.perf_counter,
) -> list[Callable[[T], Any]]:
    """The predicates in a good order for items like those in ``sample``.

    Every predicate is called on every item of the sample. With an empty sample, or if nothing in
    it is rejected, the given order is kept.
    """
    given = list(predicates)
    costs, rejected = [0.0] * len(given), [0] * len(given)
    for item in sample:
        for place, predicate in enumerate(given):
            passed, cost = _measure(predicate, item, clock)
            costs[place] += cost
            rejected[place] += not passed
    return [given[place] for place in _by_worth(costs, rejected)]


class PredicateChain(Generic[T]):
    """``chain(item)`` is ``all(p(item) for p in predicates)``, in an order that adapts.

    The first items and then one in ``sample_every`` are given to every predicate, to measure its
    cost and how often it rejects; the order follows these measurements. So predicates must be
    free of side effects and must accept every item: one that relies on an earlier one to filter
    out ``None`` would fail here. What a predicate raises is passed on.

    Use one chain per thread. Sharing one cannot change an answer, but it blurs the measurements.
    """

    def __init__(
        self,
        predicates: Iterable[Callable[[T], Any]],
        *,
        sample_every: int = 128,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        if sample_every < 1:
            raise ValueError("sample_every must be at least 1")
        self._given = list(predicates)
        self._ordered = list(self._given)
        self._order = list(range(len(self._given)))
        self._costs = [0.0] * len(self._given)
        self._rejected = [0.0] * len(self._given)
        self._samples = 0
        self._sample_every = sample_every
        self._until_sample = 1
        self._clock = clock

    @property
    def order(self) -> tuple[int, ...]:
        """The present order, as places in the sequence that was given."""
        return tuple(self._order)

    def __call__(self, item: T) -> bool:
        self._until_sample -= 1
        if self._until_sample <= 0:
            return self._sample(item)
        for predicate in self._ordered:  # noqa: SIM110 - all() would start a generator per item
            if not predicate(item):
                return False
        return True

    def _sample(self, item: T) -> bool:
        answer = True
        for place, predicate in enumerate(self._given):
            passed, cost = _measure(predicate, item, self._clock)
            self._costs[place] += cost
            self._rejected[place] += not passed
            answer = answer and passed
        self._samples += 1
        self._until_sample = 1 if self._samples < _WARM_UP else self._sample_every
        if self._samples % _MEMORY == 0:
            self._costs = [cost / 2 for cost in self._costs]
            self._rejected = [count / 2 for count in self._rejected]
        self._order = _by_worth(self._costs, self._rejected)
        self._ordered = [self._given[place] for place in self._order]
        return answer
