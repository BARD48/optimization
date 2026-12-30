"""The usual way: the best k, whatever they say."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from itertools import islice
from typing import TypeVar

from velopt.indexing.collapse_duplicates.optimized import DistinctText

T = TypeVar("T")


def first_k(items: Iterable[T], k: int, *, text: Callable[[T], str]) -> list[DistinctText[T]]:
    """Copies take places like any other item."""
    return [DistinctText(item, [item]) for item in islice(items, k)]
