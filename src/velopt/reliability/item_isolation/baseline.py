"""The usual way: a plain loop, which ends with the first item that raises."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TypeVar

from velopt.reliability.item_isolation.optimized import SweepReport

T = TypeVar("T")


def sweep(items: Iterable[T], work: Callable[[T], object]) -> SweepReport:
    done = 0
    for item in items:
        work(item)
        done += 1
    return SweepReport(done, 0, (), False)
