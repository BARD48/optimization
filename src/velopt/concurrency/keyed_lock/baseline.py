"""The usual way: one lock for everything, whatever the key is."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Hashable, Iterator
from contextlib import asynccontextmanager, contextmanager
from threading import Lock


class GlobalLock:
    """For threads. The key is accepted and ignored."""

    def __init__(self) -> None:
        self._lock = Lock()

    @contextmanager
    def hold(self, key: Hashable) -> Iterator[None]:
        with self._lock:
            yield


class AsyncGlobalLock:
    """For tasks. The key is accepted and ignored."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()

    @asynccontextmanager
    async def hold(self, key: Hashable) -> AsyncIterator[None]:
        async with self._lock:
            yield
