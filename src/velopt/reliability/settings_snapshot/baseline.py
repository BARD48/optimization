"""The usual way: whoever needs a setting reads it from the store."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any


class StoreSettings:
    """Always up to date, one read for each value, and nothing ties two values together."""

    def __init__(self, load: Callable[[], Mapping[str, Any]]) -> None:
        self._load = load

    def get(self, name: str) -> Any:
        return self._load()[name]
