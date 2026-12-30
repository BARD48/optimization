"""A circuit breaker: after several failures in a row, refuse at once instead of waiting again.

While a dependency is dead, every call to it waits for its time-out, holds a thread or a slot, and
adds load to something that tries to come back. After a few failures the answer is known. Calls are
then refused without being made; after a rest a single one is let through to look.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass


class CoolingDown(Exception):
    """The call was not made. ``retry_after`` is the rest that is left; 0 while somebody looks."""

    def __init__(self, key: Hashable, retry_after: float) -> None:
        super().__init__(f"{key!r} is not called for another {retry_after:.1f} s")
        self.key = key
        self.retry_after = retry_after


@dataclass
class _Entry:
    failures: int = 0
    opened_at: float | None = None
    probe: object | None = None


class Breaker:
    """Remembers for each key (a host, a model, a database) how its last calls went.

    ``failures`` failures in a row open the circuit for ``rest`` seconds; any success starts the
    count again. ``counts`` are the errors that mean "the dependency is in trouble". Any other
    exception proves that it answered, and is a success here: limit ``counts`` to connection errors
    and time-outs, or a series of bad requests will open the circuit. A cancelled call says
    nothing.

    Only keys with recent failures are kept, at most ``max_keys``; beyond that the one that was
    used longest ago is forgotten. Safe for threads and tasks: no lock is held during a call.
    """

    def __init__(
        self,
        *,
        failures: int = 5,
        rest: float = 30.0,
        counts: tuple[type[Exception], ...] = (ConnectionError, TimeoutError),
        max_keys: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failures < 1 or rest <= 0 or max_keys < 1:
            raise ValueError("failures and max_keys must be at least 1 and rest positive")
        self.failures = failures
        self.rest = rest
        self.counts = counts
        self.max_keys = max_keys
        self._clock = clock
        self._entries: OrderedDict[Hashable, _Entry] = OrderedDict()
        self._lock = threading.Lock()

    @contextmanager
    def guard(self, key: Hashable = None) -> Iterator[None]:
        """Put the call inside ``with breaker.guard(key):``, also around an ``await``.

        Raises :class:`CoolingDown` instead of entering the block while the circuit is open. After
        the rest one call is let in to look, and all others are still refused until it is over;
        its result closes the circuit or starts a new rest. Give the call a time limit, or a look
        that never ends keeps everybody out.
        """
        probe = self._enter(key)
        try:
            yield
        except self.counts:
            self._failed(key, probe)
            raise
        except Exception:
            self._answered(key, probe)
            raise
        except BaseException:  # cancelled: the next call may look instead
            self._stopped(key, probe)
            raise
        self._answered(key, probe)

    def state(self, key: Hashable = None) -> str:
        """``closed`` (calls are made), ``open`` (refused) or ``probing`` (one call is looking)."""
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry.opened_at is None:
                return "closed"
            return "open" if entry.probe is None else "probing"

    def _enter(self, key: Hashable) -> object | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry.opened_at is None:
                return None
            self._entries.move_to_end(key)
            left = entry.opened_at + self.rest - self._clock()
            if left > 0 or entry.probe is not None:
                raise CoolingDown(key, max(0.0, left))
            entry.probe = object()
            return entry.probe

    def _failed(self, key: Hashable, probe: object | None) -> None:
        with self._lock:
            entry = self._entries.setdefault(key, _Entry())
            self._entries.move_to_end(key)
            if len(self._entries) > self.max_keys:
                self._entries.popitem(last=False)
            if entry.opened_at is None:
                entry.failures += 1
                if entry.failures >= self.failures:
                    entry.opened_at = self._clock()
            elif probe is not None and entry.probe is probe:
                entry.opened_at, entry.probe = self._clock(), None

    def _answered(self, key: Hashable, probe: object | None) -> None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry.probe is not probe:
                return
            # An open circuit is closed only by the call that was sent to look, not by one that
            # began before the trouble and ends now.
            if entry.opened_at is None or probe is not None:
                del self._entries[key]

    def _stopped(self, key: Hashable, probe: object | None) -> None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry.probe is probe:
                entry.probe = None
