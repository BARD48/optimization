"""How long has the oldest item been waiting?

A queue of a hundred items that are done in a second is healthy, and one with a single item that
nobody has taken for an hour is not. The length says the opposite. The clock only moves forward,
so items kept in the order of their arrival are sorted by age, and the first one is the oldest.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)


class OldestWaiting(Generic[K]):
    """Remembers when each waiting item arrived. Every method is O(1) and safe for threads.

    Call :meth:`add` when an item starts to wait, and :meth:`remove` when it is taken, cancelled
    or given up, in any order. ``clock`` counts seconds and must not go backwards.
    """

    def __init__(self, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock, self._lock = clock, threading.Lock()
        # Not a dict: finding its first key gets slow once many keys before it were deleted.
        self._since: OrderedDict[K, float] = OrderedDict()

    def add(self, key: K) -> None:
        """``ValueError`` if the key is waiting already: its age would be lost."""
        with self._lock:
            if key in self._since:
                raise ValueError(f"{key!r} is waiting already")
            self._since[key] = self._clock()

    def remove(self, key: K) -> float | None:
        """How long the item has waited, in seconds, or ``None`` if it was not waiting."""
        with self._lock:
            since = self._since.pop(key, None)
            return None if since is None else self._clock() - since

    def oldest(self) -> tuple[K, float] | None:
        """The item that has waited longest and its age in seconds; ``None`` if none waits."""
        with self._lock:
            for key, since in self._since.items():
                return key, self._clock() - since
            return None

    def age(self) -> float | None:
        """The age alone. ``None``, and not zero, if nothing waits."""
        oldest = self.oldest()
        return None if oldest is None else oldest[1]

    def __len__(self) -> int:
        return len(self._since)
