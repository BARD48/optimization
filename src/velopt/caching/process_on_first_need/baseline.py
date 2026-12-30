"""The usual way: everything that is discovered is processed at once."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable
from typing import Any

from velopt.caching.process_on_first_need.optimized import ItemState, ItemView


class ProcessAll:
    def __init__(self, process: Callable[[Hashable, Any], Any]) -> None:
        self._process = process
        self._done: dict[Hashable, ItemView[Any, Any]] = {}

    def discover(self, item: Hashable, description: Any) -> None:
        result = self._process(item, description)
        self._done[item] = ItemView(item, ItemState.READY, description, result)

    def get(self, items: Iterable[Hashable]) -> list[ItemView[Any, Any]]:
        return [self._done[item] for item in dict.fromkeys(items) if item in self._done]
