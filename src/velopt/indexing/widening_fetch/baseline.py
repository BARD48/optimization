"""The two usual ways: fetch everything, or fetch a fixed multiple of k and hope."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeVar

from velopt.indexing.widening_fetch.optimized import Ending, Matching

T = TypeVar("T")
Cursor = TypeVar("Cursor")
Fetch = Callable[[Cursor | None, int], tuple[Sequence[T], Cursor | None]]


def filter_everything(
    fetch: Fetch[Cursor, T], keep: Callable[[T], object], k: int, *, page: int = 1000
) -> Matching[T]:
    """Read the source to its end, filter, cut. Always complete, and always the full price."""
    items: list[T] = []
    cursor, fetched, fetches = None, 0, 0
    while True:
        rows, cursor = fetch(cursor, page)
        fetched += len(rows)
        fetches += 1
        items += filter(keep, rows)
        if cursor is None:
            ending: Ending = "enough" if len(items) >= k else "exhausted"
            return Matching(items[:k], ending, fetched, fetches)


def fixed_overfetch(
    fetch: Fetch[Cursor, T], keep: Callable[[T], object], k: int, *, factor: int = 3
) -> Matching[T]:
    """Ask once for ``factor`` times k rows. Quick, and short of results for a strict filter."""
    rows, cursor = fetch(None, k * factor)
    items = list(filter(keep, rows))
    ending: Ending = (
        "enough" if len(items) >= k else "capped" if cursor is not None else "exhausted"
    )
    return Matching(items[:k], ending, len(rows), 1)
