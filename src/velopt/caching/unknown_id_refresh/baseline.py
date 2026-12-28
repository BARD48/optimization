"""The usual ways: reload on a timer, or for each id that is not known."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Hashable, Mapping
from typing import Generic, TypeVar

from velopt.caching.unknown_id_refresh.optimized import UnknownKey

KeyId = TypeVar("KeyId", bound=Hashable)
K = TypeVar("K")


class TimedKeys(Generic[KeyId, K]):
    """Reloads when the set is old. Until then a new key is unknown, and valid requests fail."""

    def __init__(
        self,
        load: Callable[[], Awaitable[Mapping[KeyId, K]]],
        *,
        max_age: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._load = load
        self._max_age = max_age
        self._clock = clock
        self._keys: Mapping[KeyId, K] = {}
        self._loaded_at = float("-inf")

    async def get(self, key_id: KeyId) -> K:
        if self._clock() - self._loaded_at >= self._max_age:
            began = self._clock()
            self._keys, self._loaded_at = await self._load(), began
        if key_id not in self._keys:
            raise UnknownKey(0.0)
        return self._keys[key_id]


class EagerKeys(TimedKeys[KeyId, K]):
    """Also reloads for each id that is not in the set. Anybody can make it reload at will."""

    async def get(self, key_id: KeyId) -> K:
        if key_id not in self._keys:
            began = self._clock()
            self._keys, self._loaded_at = await self._load(), began
        return await super().get(key_id)
