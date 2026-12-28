"""The usual way: a cache that is filled by its misses, also after a restart."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Generic, TypeVar

V = TypeVar("V")


class MissFilledCache(Generic[V]):
    """Whoever asks for a key first waits for it."""

    def __init__(self, load: Callable[[str], Awaitable[V]]) -> None:
        self._load = load
        self._values: dict[str, V] = {}

    def __contains__(self, key: str) -> bool:
        return key in self._values

    async def get(self, key: str) -> V:
        if key not in self._values:
            self._values[key] = await self._load(key)
        return self._values[key]
