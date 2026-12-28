"""The usual way, a plain cut, and the costly way that is right: to order everything again."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from itertools import islice
from typing import Any, TypeVar

from velopt.indexing.boundary_ties.optimized import StableTop

T = TypeVar("T")


def cut_at_k(
    rows: Iterable[T], k: int, *, score: Callable[[T], float], key: Callable[[T], Any]
) -> StableTop[T]:
    """``LIMIT k``. Whoever comes first among equal scores is in; ``key`` has no influence."""
    best = list(islice(rows, k))
    return StableTop(best, False, len(best), score(best[-1]) if best else None)


def order_everything(
    rows: Iterable[T], k: int, *, score: Callable[[T], float], key: Callable[[T], Any]
) -> StableTop[T]:
    """Read the source to its end and order by score and key."""
    ordered = sorted(rows, key=lambda row: (-score(row), key(row)))
    best = ordered[:k]
    return StableTop(best, True, len(ordered), score(best[-1]) if best else None)
