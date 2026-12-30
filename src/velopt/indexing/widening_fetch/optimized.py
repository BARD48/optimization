"""The first k results that pass a filter, from a ranked source that knows nothing of the filter."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Generic, Literal, TypeVar

T = TypeVar("T")
Cursor = TypeVar("Cursor")

#: ``enough``: k items were found. ``exhausted``: the source has no more. ``capped``: neither, but
#: ``cap`` rows were asked for; more items that pass may exist.
Ending = Literal["enough", "exhausted", "capped"]


@dataclass(frozen=True)
class Matching(Generic[T]):
    """``items`` are the first ones that pass, in the order of the source."""

    items: list[T]
    ending: Ending
    fetched: int  #: rows received from the source
    fetches: int  #: calls of the source


def first_k_matching(
    fetch: Callable[[Cursor | None, int], tuple[Sequence[T], Cursor | None]],
    keep: Callable[[T], object],
    k: int,
    *,
    first: int | None = None,
    growth: float = 2.0,
    cap: int = 10_000,
) -> Matching[T]:
    """Fetch pages, each larger than the one before, until ``k`` items pass ``keep``.

    ``fetch(cursor, limit)`` returns the next rows in rank order, at most ``limit``, and the cursor
    behind them; ``None`` asks for the beginning, and a returned ``None`` says that there is
    nothing more. The cursor must name a definite place, for example (score, id) and not the score
    alone, or rows with equal scores would be repeated or lost.

    The first page has ``first`` rows (``k`` by default) and each further one ``growth`` times as
    many. No more than ``cap`` rows are asked for altogether; look at ``ending`` to learn whether
    the answer is complete. Raises ``ValueError`` for impossible numbers or a page that is too long.
    """
    size = float(max(1, k) if first is None else first)
    if k < 0 or size < 1 or not growth >= 1 or cap < 1:
        raise ValueError("k must be at least 0, first, growth and cap at least 1")
    items: list[T] = []
    cursor: Cursor | None = None
    asked = fetched = fetches = 0
    ending: Ending = "enough"
    while len(items) < k:
        if asked >= cap:
            ending = "capped"
            break
        limit = int(min(size, cap - asked))
        rows, cursor = fetch(cursor, limit)
        if len(rows) > limit:
            raise ValueError(f"the source returned {len(rows)} rows, {limit} were asked for")
        asked += limit
        fetched += len(rows)
        fetches += 1
        items += filter(keep, rows)
        if cursor is None and len(items) < k:
            ending = "exhausted"
            break
        size *= growth
    return Matching(items[:k], ending, fetched, fetches)
