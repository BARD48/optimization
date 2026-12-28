"""The usual way: ask the conditions in the order in which they were written down."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any, TypeVar

T = TypeVar("T")


def matching(items: Iterable[T], predicates: Iterable[Callable[[T], Any]]) -> list[T]:
    """The items that pass every predicate."""
    conditions = list(predicates)
    return [item for item in items if all(condition(item) for condition in conditions)]
