"""Read many objects from a slow store a few at a time, and hand them out in order.

One by one, the time goes into waiting. All at once, everything is in memory together and the
store is flooded. A window of a few reads keeps the store busy and the memory small: a new read
starts only when the consumer has come one object further.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import AsyncGenerator, Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")


@dataclass(frozen=True)
class Item(Generic[K, V]):
    """One object. ``value`` is ``None`` and ``missing`` true when the store does not have it."""

    key: K
    value: V | None
    missing: bool = False


async def fetch_ordered(
    keys: Iterable[K],
    fetch: Callable[[K], Awaitable[V]],
    *,
    window: int = 8,
    missing: type[BaseException] | tuple[type[BaseException], ...] = (KeyError, FileNotFoundError),
) -> AsyncGenerator[Item[K, V], None]:
    """Yield an :class:`Item` for every key, in the order of ``keys``.

    At most ``window`` objects are being read, waiting for their turn, or being worked on by the
    consumer; one more if it still keeps the last item while it asks for the next.

    Exceptions of the kinds in ``missing`` mark the item as missing. Any other one is raised when
    its turn comes, after everything before it was delivered; the reads still running are then
    cancelled and waited for. The same happens when the consumer stops early or is cancelled: use
    ``contextlib.aclosing`` around the iteration, so that it happens at once.
    """
    if window < 1:
        raise ValueError("window must be at least 1")
    remaining = iter(keys)
    running: deque[tuple[K, asyncio.Task[V]]] = deque()
    try:
        while True:
            while len(running) < window:
                try:
                    key = next(remaining)
                except StopIteration:
                    break
                running.append((key, asyncio.create_task(_read(fetch, key))))
            if not running:
                return
            key, read = running[0]
            try:
                item: Item[K, V] = Item(key, await read)
            except missing:
                item = Item(key, None, missing=True)
            del read
            running.popleft()
            yield item
            del item  # it belongs to the consumer now, and may be large
    finally:
        for _, read in running:
            read.cancel()
        await asyncio.gather(*(read for _, read in running), return_exceptions=True)


async def _read(fetch: Callable[[K], Awaitable[V]], key: K) -> V:
    return await fetch(key)  # inside the task, so that every error waits for its turn
