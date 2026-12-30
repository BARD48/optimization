"""The usual way: list everything in each run."""

from __future__ import annotations

from collections.abc import MutableMapping
from typing import TypeVar

from velopt.reliability.delta_sync.optimized import ChangeSource

T = TypeVar("T")


def sync_all(source: ChangeSource[T], copy: MutableMapping[str, T]) -> int:
    """Returns the number of items received."""
    listed = dict(source.list_all())
    for item in [item for item in copy if item not in listed]:
        del copy[item]
    copy.update(listed)
    return len(listed)
