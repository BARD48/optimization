"""Let a new entry in only if it is asked for more often than the one it would replace.

A cache that takes everything and drops the oldest is emptied by a single pass over many items that
nobody needs again. Here a small, approximate count of all requests, also of those for items that
are not stored, tells which of two items is wanted more.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable
from hashlib import blake2b
from typing import Any, Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")

_ROWS = 4
_FULL = 15
_HALF = bytes(count // 2 for count in range(256))


def _plain(key: Any) -> bytes:
    if isinstance(key, str):
        return b"s" + key.encode("utf-8", "surrogatepass")
    if isinstance(key, bytes):
        return b"b" + key
    if isinstance(key, int):
        return b"i%d" % key
    raise TypeError(f"pass encode= for keys of type {type(key).__name__}")


class _Sketch:
    """Counts of up to 15 in a fixed number of bytes. An estimate may be too high, never too low.

    Each key has one place in every row, and its count is the smallest of these. When ``period``
    requests were counted, all counts are halved, so that popularity of the past fades.
    """

    def __init__(self, entries: int, seed: int) -> None:
        self._width = 1 << max(4, (8 * entries - 1).bit_length())
        self._counts = bytearray(_ROWS * self._width)
        self._salt = seed.to_bytes(8, "big")
        self._period = 10 * entries
        self._counted = 0

    def places(self, key: bytes) -> list[int]:
        digest = blake2b(key, digest_size=4 * _ROWS, salt=self._salt).digest()
        return [
            row * self._width + int.from_bytes(digest[4 * row : 4 * row + 4], "big") % self._width
            for row in range(_ROWS)
        ]

    def estimate(self, key: bytes) -> int:
        return min(self._counts[place] for place in self.places(key))

    def add(self, key: bytes) -> None:
        places = self.places(key)
        least = min(self._counts[place] for place in places)
        if least < _FULL:
            for place in places:
                if self._counts[place] == least:  # the others already count somebody else
                    self._counts[place] += 1
        self._counted += 1
        if self._counted >= self._period:
            self._counts = self._counts.translate(_HALF)
            self._counted //= 2


class FrequencyCache(Generic[K, V]):
    """Up to ``max_entries`` values, chosen by how often and how lately they are asked for.

    A new value first gets into a small window, a hundredth of the places and at least one. When it
    leaves the window, it is compared with the least recently used one of the main part: the one
    that was asked for more often stays, and in case of a tie the one that is there already.

    Keys are ``str``, ``bytes`` or ``int``; for others ``encode(key)`` must return different bytes
    for different keys. Python's own hash is not used, since it changes from process to process:
    the same requests and the same ``seed`` always give the same hits. Thread-safe.
    """

    def __init__(
        self, max_entries: int, *, encode: Callable[[K], bytes] = _plain, seed: int = 0
    ) -> None:
        if max_entries < 2:
            raise ValueError("max_entries must be at least 2")
        if not 0 <= seed < 2**64:
            raise ValueError("seed must be a number from 0 to 2**64 - 1")
        self._window_size = max(1, max_entries // 100)
        self._main_size = max_entries - self._window_size
        self._encode = encode
        self._sketch = _Sketch(max_entries, seed)
        self._lock = threading.RLock()
        self._window: OrderedDict[K, V] = OrderedDict()
        self._main: OrderedDict[K, V] = OrderedDict()
        self._counts = {"hits": 0, "misses": 0, "refused": 0}

    def get(self, key: K, default: Any = None) -> V | Any:
        """The value of ``key``, or ``default``. Every call counts as a request, also a miss."""
        encoded = self._encode(key)
        with self._lock:
            self._sketch.add(encoded)
            for part in (self._main, self._window):
                if key in part:
                    part.move_to_end(key)
                    self._counts["hits"] += 1
                    return part[key]
            self._counts["misses"] += 1
            return default

    def set(self, key: K, value: V) -> None:
        """Store ``value``. It may be gone at any later time, as in every cache.

        Ask with :meth:`get` before, as one does anyway: a key that was never asked for has a count
        of zero and soon loses its place.
        """
        self._encode(key)  # refuses a key that cannot be counted before anything is changed
        with self._lock:
            if key in self._main:
                self._main[key] = value
                self._main.move_to_end(key)
                return
            self._window[key] = value
            self._window.move_to_end(key)
            if len(self._window) <= self._window_size:
                return
            candidate, moved = self._window.popitem(last=False)
            if len(self._main) >= self._main_size:
                oldest = next(iter(self._main))
                if self._estimate(candidate) <= self._estimate(oldest):
                    self._counts["refused"] += 1
                    return
                del self._main[oldest]
            self._main[candidate] = moved

    def pop(self, key: K, default: Any = None) -> V | Any:
        """Remove ``key`` and return its value, or ``default``. Its count stays."""
        with self._lock:
            for part in (self._main, self._window):
                if key in part:
                    return part.pop(key)
            return default

    def __len__(self) -> int:
        return len(self._window) + len(self._main)

    def stats(self) -> dict[str, int]:
        """Entries now; hits, misses, and values that did not get from the window into the cache."""
        with self._lock:
            return {"entries": len(self), **self._counts}

    def _estimate(self, key: K) -> int:
        return self._sketch.estimate(self._encode(key))
