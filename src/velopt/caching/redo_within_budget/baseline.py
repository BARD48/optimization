"""The usual way: new rules drop every stored decision, and each is made again when needed."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from velopt.caching.redo_within_budget.optimized import Answer


class DropOnChange:
    def __init__(self, decide: Callable[[Any, int], Any], *, version: int = 1) -> None:
        self._decide = decide
        self.version = version
        self._store: dict[Any, Any] = {}

    def set_version(self, version: int) -> None:
        self.version = version
        self._store.clear()

    def get(self, key: Any) -> Answer[Any]:
        if key not in self._store:
            self._store[key] = self._decide(key, self.version)
        return Answer(self._store[key], self.version, True)
