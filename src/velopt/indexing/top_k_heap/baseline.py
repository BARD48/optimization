"""The usual way: sort everything, then cut off the first k."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any, TypeVar

T = TypeVar("T")


def top_k(
    items: Iterable[T],
    k: int,
    *,
    key: Callable[[T], Any] | None = None,
    reverse: bool = False,
) -> list[T]:
    """The first ``k`` items of the sorted order."""
    return sorted(items, key=key, reverse=reverse)[:k]  # type: ignore[type-var, arg-type]
