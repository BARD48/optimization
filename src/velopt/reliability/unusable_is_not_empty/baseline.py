"""The usual way: anything that cannot be parsed becomes an empty list."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeVar

T = TypeVar("T")


def items_or_nothing(raw: str, parse: Callable[[str], Sequence[T]]) -> list[T]:
    try:
        return list(parse(raw))
    except (ValueError, LookupError, TypeError, AttributeError, RecursionError):
        return []
