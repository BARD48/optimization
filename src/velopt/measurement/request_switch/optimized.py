"""Compare two variants inside one running program, chosen for each request.

Two builds that are started one after the other differ in more than the change: caches, connection
pools, memory layout, the hour of the day. Here both variants live in the same program. Each
request says which one it wants, the choice travels with the request through all functions and
tasks, and what was really used is recorded, so that figures can be divided by variant afterwards.
"""

from __future__ import annotations

import threading
from collections import Counter
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Generic, TypeVar

T = TypeVar("T")


class Switchable(Generic[T]):
    """One point of the program that has several variants: functions, settings, objects.

    ``with switch.use(name) as used:`` decides for everything inside of the block, and
    :meth:`current` returns the variant wherever it is needed. Outside of a block, and for a name
    that is unknown or ``None``, the default is used: a request must not fail because of a wrong
    header.

    Create it once, at module level. The choice belongs to the context: tasks started in the block
    inherit it, other requests do not see it. ``asyncio.to_thread`` passes it on, a plain thread or
    ``executor.submit`` does not. Safe for threads.
    """

    def __init__(self, name: str, variants: Mapping[str, T], *, default: str) -> None:
        if default not in variants:
            raise ValueError(f"the default {default!r} is not one of the variants")
        self.name, self.default = name, default
        self._variants = dict(variants)
        self._chosen: ContextVar[str] = ContextVar(f"switch-{name}", default=default)
        self._used: Counter[str] = Counter()
        self._unknown = 0
        self._lock = threading.Lock()

    @contextmanager
    def use(self, wanted: str | None) -> Iterator[str]:
        """Choose for the block, and yield the name that is really used: write it to the log.

        Counts one request. A block inside of another one overrides it until it ends.
        """
        used = wanted if wanted in self._variants and wanted is not None else self.default
        with self._lock:
            self._used[used] += 1
            self._unknown += wanted is not None and used != wanted
        token = self._chosen.set(used)
        try:
            yield used
        finally:
            self._chosen.reset(token)

    def current(self) -> T:
        """The variant of the present request."""
        return self._variants[self._chosen.get()]

    @property
    def chosen(self) -> str:
        """The name of the variant of the present request."""
        return self._chosen.get()

    def counts(self) -> dict[str, int]:
        """The requests of every variant so far, zeros included."""
        with self._lock:
            return {name: self._used[name] for name in self._variants}

    def shares(self) -> dict[str, float]:
        """:meth:`counts` as shares of all requests; all zero before the first one."""
        counts = self.counts()
        total = sum(counts.values())
        return {name: count / total if total else 0.0 for name, count in counts.items()}

    @property
    def unknown(self) -> int:
        """Requests that asked for a variant that does not exist and got the default."""
        with self._lock:
            return self._unknown
