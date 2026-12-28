"""The usual way: a loop."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TypeVar

T = TypeVar("T")
R = TypeVar("R")


def map_in_a_loop(function: Callable[[T], R], items: Iterable[T]) -> list[R]:
    return [function(item) for item in items]
