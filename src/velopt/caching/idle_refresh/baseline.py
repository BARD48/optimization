"""The usual way: an entry ends, and the next caller waits for a new one."""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class OnRequest(Generic[K, V]):
    """The same ``get``. A round does nothing."""

    def __init__(
        self,
        load: Callable[[K], Awaitable[V]],
        *,
        lifetime: float,
        max_entries: int = 1000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._load = load
        self._lifetime = lifetime
        self._max_entries = max_entries
        self._clock = clock
        self._entries: OrderedDict[K, tuple[V, float]] = OrderedDict()

    async def get(self, key: K) -> V:
        now = self._clock()
        held = self._entries.get(key)
        if held is not None and now - held[1] < self._lifetime:
            self._entries.move_to_end(key)
            return held[0]
        value = await self._load(key)
        self._entries[key] = (value, now)
        self._entries.move_to_end(key)
        if len(self._entries) > self._max_entries:
            self._entries.popitem(last=False)
        return value

    async def round(self) -> int:
        return 0

    async def aclose(self) -> None:
        self._entries.clear()
