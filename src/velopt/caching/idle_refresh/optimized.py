"""Use quiet moments to renew what would soon make somebody wait.

In a plain cache the most popular entry ends like any other one, and the next caller pays for it,
most likely when there is much to do. Here entries that are used and no longer young are loaded
again ahead of time, but only while the program says that it is idle.
"""

from __future__ import annotations

import asyncio
import heapq
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Hashable
from dataclasses import dataclass
from typing import Any, Generic, Self, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


@dataclass
class _Held(Generic[V]):
    value: V
    began: float  # when its load began: the source may have changed while it was being read
    uses: int = 0  # since then


class IdleRefresher(Generic[K, V]):
    """Up to ``max_entries`` values of ``load(key)``, each used until it is ``lifetime`` old.

    Every ``every`` seconds a round looks for entries that are at least ``refresh_after`` old and
    were used since they were loaded. If ``is_idle()`` is true, up to ``per_round`` of them are
    loaded again, one after the other, the ones with the most uses times age first. ``is_idle`` is
    asked before each of them, so a round ends when work arrives.

    At most one load runs for a key, whoever wants it. If a load ahead of time fails, the old value
    stays until its own end, and the key is not tried ahead of time again before somebody has used
    it. For coroutines of one event loop; not thread-safe. Use it as ``async with``, which starts
    the rounds and stops them.
    """

    def __init__(
        self,
        load: Callable[[K], Awaitable[V]],
        *,
        is_idle: Callable[[], bool],
        lifetime: float,
        refresh_after: float | None = None,
        per_round: int = 4,
        every: float = 1.0,
        max_entries: int = 1000,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ) -> None:
        refresh_after = lifetime / 2 if refresh_after is None else refresh_after
        if not 0 <= refresh_after < lifetime:
            raise ValueError("0 <= refresh_after < lifetime is needed")
        if per_round < 1 or max_entries < 1 or not every > 0:
            raise ValueError("per_round and max_entries must be at least 1, every above 0")
        self._load = load
        self._is_idle = is_idle
        self._lifetime = lifetime
        self._refresh_after = refresh_after
        self._per_round = per_round
        self._every = every
        self._max_entries = max_entries
        self._clock = clock
        self._sleep = sleep
        self._entries: OrderedDict[K, _Held[V]] = OrderedDict()
        self._loading: dict[K, asyncio.Task[V]] = {}
        self._rounds: asyncio.Task[None] | None = None
        self._closed = False
        #: Values loaded ahead of time, and the last exception that happened while doing so.
        self.refreshed = 0
        self.last_error: Exception | None = None

    async def get(self, key: K) -> V:
        """The value of ``key``: at once if it is young enough, otherwise after a load.

        Callers that need the same load share it, and one who is cancelled does not stop it for the
        others. Raises what ``load`` raised, and ``RuntimeError`` after :meth:`aclose`.
        """
        if self._closed:
            raise RuntimeError("the cache was closed")
        held = self._entries.get(key)
        if held is not None:
            if self._clock() - held.began < self._lifetime:
                held.uses += 1
                self._entries.move_to_end(key)
                return held.value
            del self._entries[key]
        task = self._loading.get(key) or self._start_load(key)
        await asyncio.wait({task})
        if task.cancelled():
            raise RuntimeError("the cache was closed")
        return task.result()

    async def round(self) -> int:
        """Look once for entries to load again, and load them; returns how many succeeded.

        The started cache does this by itself. Calling it from elsewhere, such as an idle hook, is
        possible as well.
        """
        now = self._clock()
        due = [
            (held.uses * (now - held.began), key)
            for key, held in self._entries.items()
            if held.uses
            and self._refresh_after <= now - held.began < self._lifetime
            and key not in self._loading
        ]
        done = 0
        for _, key in heapq.nlargest(self._per_round, due, key=lambda pair: pair[0]):
            if self._closed or not self._is_idle():
                break
            if key in self._loading or key not in self._entries:
                continue  # things have moved on while the ones before were loading
            self._entries[key].uses = 0
            task = self._start_load(key)
            await asyncio.wait({task})
            if task.cancelled():
                break
            error = task.exception()
            if isinstance(error, Exception):
                self.last_error = error
            elif error is not None:
                raise error
            else:
                done += 1
        self.refreshed += done
        return done

    def start(self) -> None:
        """Begin the rounds. Needs a running event loop."""
        if self._closed or self._rounds is not None:
            raise RuntimeError("already started or closed")
        self._rounds = asyncio.get_running_loop().create_task(self._run())

    async def aclose(self) -> None:
        """Stop the rounds and all loads, and wait for their end. May be called more than once."""
        self._closed = True
        self._entries.clear()
        tasks = {*self._loading.values(), *([self._rounds] if self._rounds else [])}
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks)

    async def __aenter__(self) -> Self:
        self.start()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    def __len__(self) -> int:
        return len(self._entries)

    async def _run(self) -> None:
        while True:
            await self._sleep(self._every)
            try:
                await self.round()
            except Exception as error:  # is_idle failed: a bad signal must not end the rounds
                self.last_error = error

    def _start_load(self, key: K) -> asyncio.Task[V]:
        task = asyncio.get_running_loop().create_task(self._load_one(key))
        self._loading[key] = task

        def finished(task: asyncio.Task[V]) -> None:
            if self._loading.get(key) is task:
                del self._loading[key]
            if not task.cancelled():
                task.exception()  # seen: whoever waits gets it, and a round keeps it

        task.add_done_callback(finished)
        return task

    async def _load_one(self, key: K) -> V:
        began = self._clock()
        value = await self._load(key)
        if not self._closed:
            if key not in self._entries and len(self._entries) >= self._max_entries:
                self._entries.popitem(last=False)
            uses = self._entries[key].uses if key in self._entries else 0
            self._entries[key] = _Held(value, began, uses)
        return value
