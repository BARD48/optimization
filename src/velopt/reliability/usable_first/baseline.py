"""The usual way: one pipeline. The item appears when its last step is done, or not at all."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any


class Pipeline:
    """Runs all steps of an item and then stores it."""

    def __init__(self, enrichments: Mapping[str, Callable[[Any], Any]]) -> None:
        self._enrichments = enrichments
        self.items: dict[str, tuple[Any, dict[str, Any]]] = {}

    def add(self, key: str, value: Any) -> None:
        """An enrichment that fails keeps the whole item from being stored."""
        extras = {name: enrich(value) for name, enrich in self._enrichments.items()}
        self.items[key] = (value, extras)
