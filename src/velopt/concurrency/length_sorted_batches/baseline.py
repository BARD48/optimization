"""The usual way: fill each batch with the items as they come."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import TypeVar

from velopt.concurrency.length_sorted_batches.optimized import PaddedBatch

T = TypeVar("T")
R = TypeVar("R")


def batches_in_order(
    items: Iterable[T],
    *,
    budget: int,
    size: Callable[[T], int] = len,  # type: ignore[assignment]
) -> Iterator[PaddedBatch[T]]:
    """The same budget, but one long item decides how much padding all others get."""
    batch: list[T] = []
    first = longest = 0
    for item in items:
        longer = max(1, longest, size(item))
        if batch and longer * (len(batch) + 1) > budget:
            yield PaddedBatch(tuple(range(first, first + len(batch))), batch, longest)
            first += len(batch)
            batch, longer = [], max(1, size(item))
        batch.append(item)
        longest = longer
    if batch:
        yield PaddedBatch(tuple(range(first, first + len(batch))), batch, longest)


def map_in_order(
    compute: Callable[[list[T]], Sequence[R]],
    items: Iterable[T],
    *,
    budget: int,
    size: Callable[[T], int] = len,  # type: ignore[assignment]
) -> Iterator[R]:
    for batch in batches_in_order(items, budget=budget, size=size):
        yield from compute(batch.items)
