"""A small limit for each user on top of the limit for all, counting those who wait as well.

A global limit protects the service, not its users from each other: one client that sends a hundred
requests at once takes all slots and the whole queue. Here each key may have only a few requests in
the house, running or waiting. One more is refused at once and told when to try again.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterator
from contextlib import contextmanager
from threading import Lock


class TooManyInFlight(RuntimeError):
    """This key has as many requests under way as it may have. ``retry_after`` is in seconds."""

    def __init__(self, key: Hashable, limit: int, retry_after: float) -> None:
        super().__init__(f"{key!r} has {limit} requests under way; retry in {retry_after:g} s")
        self.key = key
        self.limit = limit
        self.retry_after = retry_after


class PerKeyLimit:
    """At most ``per_key`` admissions for each key at any time.

    ``admit`` never waits, so it works in threads and in coroutines alike. Enter it *before* the
    global limit, so that a request which waits there counts already. A key is in the table only
    while it has a request under way. Safe to use from many threads.
    """

    def __init__(self, per_key: int, *, retry_after: float = 1.0) -> None:
        if per_key < 1:
            raise ValueError("per_key must be at least 1")
        if retry_after < 0:
            raise ValueError("retry_after must not be negative")
        self._per_key = per_key
        self._retry_after = retry_after
        self._lock = Lock()
        self._counts: dict[Hashable, int] = {}

    def __len__(self) -> int:
        """How many keys have a request under way."""
        return len(self._counts)

    def in_flight(self, key: Hashable) -> int:
        return self._counts.get(key, 0)

    @contextmanager
    def admit(self, key: Hashable) -> Iterator[None]:
        """Count one request of ``key`` for the length of a ``with`` block.

        Raises :class:`TooManyInFlight` at once if the key is at its limit. The place is given back
        however the block ends: normally, by an error, or by cancellation.
        """
        with self._lock:
            count = self._counts.get(key, 0)
            if count >= self._per_key:
                raise TooManyInFlight(key, self._per_key, self._retry_after)
            self._counts[key] = count + 1
        try:
            yield
        finally:
            with self._lock:
                left = self._counts[key] - 1
                if left:
                    self._counts[key] = left
                else:
                    del self._counts[key]
