"""Two usual ways: load everything each time, or make the stamp from everything."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Sequence
from typing import Generic, TypeVar

T = TypeVar("T")


class ReloadedValue(Generic[T]):
    """Always right, and always at full price."""

    def __init__(self, load: Callable[[], tuple[str, T]]) -> None:
        self._load = load
        self.loads = 0

    def get(self) -> T:
        self.loads += 1
        return self._load()[1]


def whole_row_stamp(rows: Iterable[Sequence[object]]) -> str:
    """A stamp of all columns: nothing can be forgotten, but every value must be read."""
    return hashlib.sha256(json.dumps([list(row) for row in rows]).encode()).hexdigest()
