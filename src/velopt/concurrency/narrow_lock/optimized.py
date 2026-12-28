"""Hold the lock for the table, not for the work: check, compute outside, check again, publish.

A lock around "look it up, and compute it if it is missing" makes every caller wait for the slowest
computation, also callers whose value is already there. The table needs protection for two short
moments only; the work between them needs none.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from threading import Lock
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class KeyedStore(Generic[K, V]):
    """A table of computed values, safe to use from many threads.

    Every caller of a key gets the same object. Two callers that miss at the same time may both
    compute it: the first to finish is published, the other's value is dropped. So ``compute`` must
    be free of side effects. It runs without the lock, and may use the store itself.
    """

    def __init__(self) -> None:
        self._lock = Lock()
        self._values: dict[K, V] = {}
        self._discards = 0
        self._dropped = 0

    def __len__(self) -> int:
        return len(self._values)

    @property
    def dropped(self) -> int:
        """How many values were computed in vain because another caller was first."""
        return self._dropped

    def get(self, key: K, compute: Callable[[K], V]) -> V:
        """The value of ``key``, from ``compute(key)`` if it is not there yet.

        An error of ``compute`` goes to its own caller, and nothing is stored.
        """
        with self._lock:
            if key in self._values:
                return self._values[key]
            discards = self._discards
        value = compute(key)
        with self._lock:
            if key in self._values:
                self._dropped += 1
                return self._values[key]
            # After a discard the value may come from outdated input: give it, do not keep it.
            if discards == self._discards:
                self._values[key] = value
            return value

    def discard(self, key: K) -> None:
        """Forget ``key``. A computation that began earlier will not bring an old value back."""
        with self._lock:
            self._discards += 1
            self._values.pop(key, None)
