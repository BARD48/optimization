"""The usual way: build the cache, run the requests through it, and read the hit ratio."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Hashable, Iterable, Sequence


class CountingCache:
    """A cache that drops the least recently used entry, with a lifetime for its entries."""

    def __init__(self, size: int | None = None, lifetime: float | None = None) -> None:
        self.size, self.lifetime, self.hits = size, lifetime, 0
        self._entries: OrderedDict[Hashable, float] = OrderedDict()

    def ask(self, key: Hashable, now: float = 0.0) -> bool:
        """Whether the request was a hit. A miss stores the entry."""
        stored = self._entries.get(key)
        if stored is not None and (self.lifetime is None or now - stored <= self.lifetime):
            self._entries.move_to_end(key)
            self.hits += 1
            return True
        self._entries[key] = now
        self._entries.move_to_end(key)
        if self.size is not None and len(self._entries) > self.size:
            self._entries.popitem(last=False)
        return False


def measured_hits(
    keys: Sequence[Hashable],
    sizes: Iterable[int | None],
    times: Sequence[float] | None = None,
    lifetime: float | None = None,
) -> dict[int | None, int]:
    """The hits of one cache for each size, each fed with all requests."""
    found = {}
    for size in sizes:
        cache = CountingCache(size, lifetime)
        for number, key in enumerate(keys):
            cache.ask(key, times[number] if times is not None else 0.0)
        found[size] = cache.hits
    return found
