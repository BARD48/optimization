"""Batches of items of similar length.

Code that works on a rectangle, a model or a matrix library, fills up every item of a batch to the
length of the longest one. In the order of arrival nearly every batch gets one long item, and most
of the rectangle is padding. Sorted by length, neighbours are alike, and the results are put back
into the order of arrival afterwards.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from itertools import count, islice
from typing import Generic, TypeVar

T = TypeVar("T")
R = TypeVar("R")


@dataclass(frozen=True)
class PaddedBatch(Generic[T]):
    """``items`` with their places in the input, and the length of the longest one."""

    indexes: tuple[int, ...]
    items: list[T]
    longest: int

    @property
    def cells(self) -> int:
        """What the batch takes with all items filled up to the longest."""
        return self.longest * len(self.items)


def batches_by_length(
    items: Iterable[T],
    *,
    budget: int,
    window: int = 1024,
    size: Callable[[T], int] = len,  # type: ignore[assignment]
) -> Iterator[PaddedBatch[T]]:
    """Yield every item exactly once, in batches of at most ``budget`` cells.

    ``window`` items are read ahead and sorted by ``size``, the shortest first; items of equal size
    keep their order. A batch never reaches over the end of a window, so ``items`` may be an
    endless stream. An item that is larger than the budget makes a batch of its own. An empty item
    counts as one cell.

    Raises ``ValueError`` for a ``budget`` or ``window`` below 1, and for a negative size.
    """
    if budget < 1 or window < 1:
        raise ValueError("budget and window must be at least 1")
    return _batches(iter(items), budget, window, size)


def _batches(
    items: Iterator[T], budget: int, window: int, size: Callable[[T], int]
) -> Iterator[PaddedBatch[T]]:
    numbers = count()
    while ahead := [(size(item), next(numbers), item) for item in islice(items, window)]:
        ahead.sort(key=lambda entry: entry[0])
        if ahead[0][0] < 0:
            raise ValueError(f"the size of item {ahead[0][1]} is negative")
        first = 0
        for end in range(1, len(ahead) + 1):
            # Sizes rise, so the next item would be the longest of the batch.
            if end == len(ahead) or max(1, ahead[end][0]) * (end + 1 - first) > budget:
                part = ahead[first:end]
                yield PaddedBatch(
                    tuple(index for _, index, _ in part),
                    [item for _, _, item in part],
                    max(1, part[-1][0]),
                )
                first = end


def map_by_length(
    compute: Callable[[list[T]], Sequence[R]],
    items: Iterable[T],
    *,
    budget: int,
    window: int = 1024,
    size: Callable[[T], int] = len,  # type: ignore[assignment]
) -> Iterator[R]:
    """Yield the result for each item, in the order of the items.

    ``compute(batch)`` returns one result for each item it is given. A result is yielded as soon as
    all results before it are there, so at most ``window`` of them are held.

    Raises what ``compute`` raises, and ``ValueError`` if it returns another number of results.
    """
    ready: dict[int, R] = {}
    due = 0
    for batch in batches_by_length(items, budget=budget, window=window, size=size):
        results = compute(batch.items)
        if len(results) != len(batch.items):
            raise ValueError(f"{len(results)} results for {len(batch.items)} items")
        ready.update(zip(batch.indexes, results, strict=True))
        while due in ready:
            yield ready.pop(due)
            due += 1
