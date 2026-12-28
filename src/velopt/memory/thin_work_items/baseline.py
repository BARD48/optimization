"""The usual way: the queue holds the objects themselves, with their position."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def whole(items: Iterable[Any]) -> list[tuple[int, Any]]:
    return list(enumerate(items))
