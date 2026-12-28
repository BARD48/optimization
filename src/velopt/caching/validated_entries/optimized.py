"""Check a result before it is stored and again before it is reused.

A cache repeats whatever it was given. An empty answer after a hiccup, a truncated text or a link
that has expired is then served until the entry's end, although a new attempt would have worked.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Any, Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class ValidatedCache(Generic[K, V]):
    """At most ``max_entries`` results, the least recently used one removed first.

    ``useful(value)`` decides whether a new result is worth storing; ``valid(value)`` decides at
    each read whether a stored one can still be used. If ``valid`` is left out, a stored result
    stays valid. An invalid entry counts as a miss and is removed. A check that raises an
    :class:`Exception` counts as "no": a doubtful result is computed again, never served.

    Thread-safe. The checks and the computation run outside the lock.
    """

    def __init__(
        self,
        *,
        useful: Callable[[V], bool],
        valid: Callable[[V], bool] | None = None,
        max_entries: int = 1000,
    ) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._useful = useful
        self._valid = valid
        self._max_entries = max_entries
        self._lock = threading.RLock()
        self._entries: OrderedDict[K, V] = OrderedDict()
        self._counts = {"hits": 0, "misses": 0, "invalid": 0, "refused": 0, "check_errors": 0}

    def get(self, key: K, default: Any = None) -> V | Any:
        """A stored result that is still valid, or ``default``."""
        with self._lock:
            if key not in self._entries:
                self._counts["misses"] += 1
                return default
            value = self._entries[key]
        if self._valid is None or self._passes(self._valid, value):
            with self._lock:
                self._counts["hits"] += 1
                if key in self._entries:
                    self._entries.move_to_end(key)
            return value
        with self._lock:
            self._counts["misses"] += 1
            self._counts["invalid"] += 1
            # Another thread may have stored a better one while this one was being checked.
            if key in self._entries and self._entries[key] is value:
                del self._entries[key]
        return default

    def set(self, key: K, value: V) -> bool:
        """Store ``value`` if it is useful. If not, return ``False`` and keep what was there."""
        if not self._passes(self._useful, value):
            with self._lock:
                self._counts["refused"] += 1
            return False
        with self._lock:
            self._entries[key] = value
            self._entries.move_to_end(key)
            if len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)
        return True

    def get_or_compute(self, key: K, compute: Callable[[], V]) -> V:
        """The stored result, or a new one.

        A new result is returned to the caller even if it is not useful, but then it is not stored,
        so the next call tries again. An exception of ``compute`` reaches the caller.
        """
        missing = object()
        found = self.get(key, missing)
        if found is not missing:
            return found
        value = compute()
        self.set(key, value)
        return value

    def __len__(self) -> int:
        return len(self._entries)

    def stats(self) -> dict[str, int]:
        """Entries now; and since the start: hits, misses (``invalid`` ones are among them), results
        refused at :meth:`set`, and checks that raised."""
        with self._lock:
            return {"entries": len(self._entries), **self._counts}

    def _passes(self, check: Callable[[V], bool], value: V) -> bool:
        try:
            return bool(check(value))
        except Exception:
            with self._lock:
                self._counts["check_errors"] += 1
            return False
