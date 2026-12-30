"""The usual way: read one, work on it, read the next."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Awaitable, Callable, Iterable
from typing import TypeVar

from velopt.io.windowed_fetch.optimized import Item

K = TypeVar("K")
V = TypeVar("V")


async def fetch_one_by_one(
    keys: Iterable[K],
    fetch: Callable[[K], Awaitable[V]],
    *,
    missing: type[BaseException] | tuple[type[BaseException], ...] = (KeyError, FileNotFoundError),
) -> AsyncGenerator[Item[K, V], None]:
    for key in keys:
        try:
            item: Item[K, V] = Item(key, await fetch(key))
        except missing:
            item = Item(key, None, missing=True)
        yield item
