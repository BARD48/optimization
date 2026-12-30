"""Skip a reload when the number of rows and the time of the latest change are the same.

**This misses changes.** One row deleted and another inserted with an older time, or a writer whose
transaction becomes visible after a later one, leave both values as they were. It is kept as an
experiment, because it is a common shortcut and its failure is easy to overlook.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable
from typing import Any, Generic, NamedTuple, TypeVar

T = TypeVar("T")


class Fingerprint(NamedTuple):
    """How many rows there are, and the largest time of change (``None`` without rows)."""

    count: int
    latest: Any


def fingerprint_of(times: Iterable[Any]) -> Fingerprint:
    """The fingerprint of rows with these times of change. A database computes the same with
    ``SELECT count(*), max(updated_at)``."""
    count, latest = 0, None
    for moment in times:
        count += 1
        if latest is None or moment > latest:
            latest = moment
    return Fingerprint(count, latest)


class FingerprintedValue(Generic[T]):
    """A value that is loaded again only when the fingerprint of its source is different.

    ``load`` returns the fingerprint and the value, from one snapshot of the source. A change that
    leaves the fingerprint as it is goes unnoticed until the next one that does not. Thread-safe;
    exceptions reach the caller, and the old value stays.
    """

    def __init__(
        self, read: Callable[[], Fingerprint], load: Callable[[], tuple[Fingerprint, T]]
    ) -> None:
        self._read = read
        self._load = load
        self._lock = threading.Lock()
        self._held: tuple[Fingerprint, T] | None = None
        #: How often ``load`` was called.
        self.loads = 0

    def get(self) -> T:
        """The value, which is up to date only if every change moved the count or the time."""
        with self._lock:
            if self._held is None or self._read() != self._held[0]:
                self.loads += 1
                self._held = self._load()
            return self._held[1]
