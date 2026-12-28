"""The usual way: give the whole batch to the function, each time."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import TypeVar

T = TypeVar("T")
V = TypeVar("V")


def compute_all(items: Iterable[T], compute: Callable[[list[T]], Sequence[V]]) -> list[V]:
    """One result for each item, computed anew."""
    batch = list(items)
    return list(compute(batch)) if batch else []
