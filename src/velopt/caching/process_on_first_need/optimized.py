"""Process an item fully the first time somebody asks for it, and never before.

Discovery stores only a cheap description, so that the item can be listed and found. The first
request for it starts the full processing in a worker thread and waits for a limited time; the
work goes on after that and its result serves everybody. A description is never presented as a
processed item.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Hashable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from enum import Enum
from threading import Lock
from typing import Any, Generic, TypeVar

D = TypeVar("D")
R = TypeVar("R")


class ItemState(Enum):
    DISCOVERED = "discovered"
    QUEUED = "queued"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class ItemView(Generic[D, R]):
    """``result`` is set only in state ``READY``, ``error`` only in ``FAILED``."""

    item: Hashable
    state: ItemState
    description: D
    result: R | None = None
    error: str | None = None


@dataclass
class _Entry:
    description: Any
    state: ItemState = ItemState.DISCOVERED
    result: Any = None
    error: str | None = None
    failed_at: float = 0.0
    future: Future[None] | None = None


class OnNeed(Generic[D, R]):
    """``process(item, description)`` runs at most once at a time for each item, in ``workers``
    threads. ``allowed(user, item, description)`` decides who may see an item, its description
    included; a refused item looks like an unknown one. A failed item is tried again when it is
    asked for ``retry_after`` seconds later. Thread-safe. Call :meth:`close` at the end.
    """

    def __init__(
        self,
        process: Callable[[Hashable, D], R],
        *,
        workers: int = 4,
        retry_after: float = 60.0,
        allowed: Callable[[Any, Hashable, D], bool] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if workers < 1:
            raise ValueError("workers must be at least 1")
        if not retry_after >= 0:
            raise ValueError("retry_after must not be negative")
        self._process = process
        self._retry_after = retry_after
        self._allowed = allowed
        self._clock = clock
        self._lock = Lock()
        self._entries: dict[Hashable, _Entry] = {}
        self._pool = ThreadPoolExecutor(workers, thread_name_prefix="on-need")

    def discover(self, item: Hashable, description: D) -> None:
        """Note an item. A changed description forgets what was processed from the old one."""
        with self._lock:
            entry = self._entries.get(item)
            if entry is None or entry.description != description:
                self._entries[item] = _Entry(description)

    def listing(self, user: Any = None) -> list[ItemView[D, R]]:
        """Every item the user may see, as it is now. Starts nothing."""
        with self._lock:
            entries = list(self._entries.items())
        return [self._view(i, e) for i, e in entries if self._may(user, i, e.description)]

    def get(
        self,
        items: Iterable[Hashable],
        *,
        user: Any = None,
        max_wait: float = 1.0,
        max_items: int = 10,
    ) -> list[ItemView[D, R]]:
        """The asked items, processed if they can be within ``max_wait`` seconds.

        At most ``max_items`` new processing runs are started by one call; the items beyond that
        stay ``DISCOVERED``. Items already queued are waited for as well. Unknown and refused
        items are left out. What ``allowed`` raises is raised.
        """
        if not 0 <= max_wait < math.inf or max_items < 0:
            raise ValueError("max_wait and max_items must be 0 or more")
        wanted, seen = [], set()
        for item in items:
            entry = self._entries.get(item)
            if item not in seen and entry and self._may(user, item, entry.description):
                wanted.append((item, entry))
            seen.add(item)
        running: list[Future[None]] = []
        started = 0
        with self._lock:
            for item, entry in wanted:
                retry = (
                    entry.state is ItemState.FAILED
                    and self._clock() - entry.failed_at >= self._retry_after
                )
                if (entry.state is ItemState.DISCOVERED or retry) and started < max_items:
                    entry.state, entry.error = ItemState.QUEUED, None
                    entry.future = self._pool.submit(self._run, item, entry)
                    started += 1
                if entry.state is ItemState.QUEUED and entry.future:
                    running.append(entry.future)
        if running and max_wait:
            wait(running, timeout=max_wait)
        return [self._view(item, entry) for item, entry in wanted]

    def close(self, *, wait_for_work: bool = True) -> None:
        """Stop the workers; with ``wait_for_work=False`` work not yet started is dropped."""
        self._pool.shutdown(wait=True, cancel_futures=not wait_for_work)
        with self._lock:
            for entry in self._entries.values():
                if entry.state is ItemState.QUEUED and entry.future and entry.future.cancelled():
                    entry.state = ItemState.DISCOVERED

    def _may(self, user: Any, item: Hashable, description: D) -> bool:
        return self._allowed is None or bool(self._allowed(user, item, description))

    def _view(self, item: Hashable, entry: _Entry) -> ItemView[D, R]:
        with self._lock:
            return ItemView(item, entry.state, entry.description, entry.result, entry.error)

    def _run(self, item: Hashable, entry: _Entry) -> None:
        try:
            result = self._process(item, entry.description)
        except BaseException as error:
            with self._lock:
                entry.state, entry.failed_at = ItemState.FAILED, self._clock()
                entry.error = f"{type(error).__name__}: {error}"
        else:
            with self._lock:
                entry.state, entry.result = ItemState.READY, result
