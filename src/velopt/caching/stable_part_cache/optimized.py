"""Cache only the part of a result that is costly to make and does not change quickly.

A result often joins a slow decision (which columns, which plan, which template) with a list that
is cheap to read and changes all the time. Caching the whole either serves an old list or has to
expire after seconds. Here the decision is cached and the list is read for every request. The
decision must not depend on the list; ``parity=True`` checks exactly that, in tests.

Access checks belong to the fresh read, which runs every time.
"""

from __future__ import annotations

import math
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from threading import Lock
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)
Q = TypeVar("Q", bound=Hashable)
D = TypeVar("D")
F = TypeVar("F")
R = TypeVar("R")


class ParityError(AssertionError):
    """A cached decision differs from a new one: it depends on something that changes."""


@dataclass(frozen=True)
class Joined(Generic[R]):
    """``stale`` says that the fresh part could not be read and the last known one was used."""

    value: R
    decision_cached: bool
    stale: bool = False


class StablePartCache(Generic[K, Q, D, F, R]):
    """``join(decide(key), fresh(query))``, with only ``decide`` cached.

    Decisions are kept for ``ttl`` seconds, at most ``max_entries`` of them. The last fresh part of
    a query is remembered only for :meth:`get` with ``allow_stale=True``, which uses it when
    ``fresh`` raises one of ``unreachable``; any other error, a refused access among them, is raised
    and the remembered part is dropped. Thread-safe; two threads missing one key both decide.
    """

    def __init__(
        self,
        decide: Callable[[K], D],
        fresh: Callable[[Q], F],
        join: Callable[[D, F], R],
        *,
        ttl: float = math.inf,
        max_entries: int = 1024,
        unreachable: tuple[type[Exception], ...] = (ConnectionError, TimeoutError),
        parity: bool = False,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not ttl > 0:
            raise ValueError("ttl must be positive")
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._decide = decide
        self._fresh = fresh
        self._join = join
        self._ttl = ttl
        self._most = max_entries
        self._unreachable = unreachable
        self._parity = parity
        self._clock = clock
        self._lock = Lock()
        self._decisions: OrderedDict[K, tuple[float, D]] = OrderedDict()
        self._parts: OrderedDict[Q, F] = OrderedDict()
        self._version = 0

    def get(self, key: K, query: Q, *, allow_stale: bool = False) -> Joined[R]:
        stale = False
        try:
            part = self._fresh(query)
        except self._unreachable:
            with self._lock:
                if not allow_stale or query not in self._parts:
                    raise
                part, stale = self._parts[query], True
        except BaseException:
            with self._lock:
                self._parts.pop(query, None)
            raise
        else:
            with self._lock:
                self._remember(self._parts, query, part)
        decision, cached = self._decision(key)
        return Joined(self._join(decision, part), cached, stale)

    def invalidate(self, key: K | None = None) -> None:
        """Forget one decision, or all of them. A decision under way is not kept."""
        with self._lock:
            self._version += 1
            if key is None:
                self._decisions.clear()
            else:
                self._decisions.pop(key, None)

    def _decision(self, key: K) -> tuple[D, bool]:
        with self._lock:
            entry = self._decisions.get(key)
            version = self._version
            if entry is not None and entry[0] > self._clock():
                self._decisions.move_to_end(key)
            else:
                entry = None
        if entry is not None:
            if self._parity and (again := self._decide(key)) != entry[1]:
                raise ParityError(f"{key!r}: cached {entry[1]!r}, decided now {again!r}")
            return entry[1], True
        until = self._clock() + self._ttl
        decision = self._decide(key)
        with self._lock:
            if version == self._version:
                self._remember(self._decisions, key, (until, decision))
        return decision, False

    def _remember(self, store: OrderedDict, key: Hashable, value: object) -> None:
        store[key] = value
        store.move_to_end(key)
        while len(store) > self._most:
            store.popitem(last=False)
