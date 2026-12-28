"""The usual way: keep a list and read all of it for every question."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable
from typing import TypeVar

T = TypeVar("T")


def find(records: Iterable[T], key: Callable[[T], Hashable], wanted: Hashable) -> list[T]:
    """The records whose key equals ``wanted``, in their original order."""
    return [record for record in records if key(record) == wanted]


def find_any(
    records: Iterable[T], key: Callable[[T], Hashable], wanted: Iterable[Hashable]
) -> list[T]:
    """The records whose key is one of ``wanted``, in their original order."""
    keys = set(wanted)
    return [record for record in records if key(record) in keys]
