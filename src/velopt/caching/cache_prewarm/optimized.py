"""A cache that is warm again soon after a restart.

A restart empties a cache in memory, and the first request for each key pays for it, all of them at
the same time. The keys that will be asked for are known: they are the ones used most before. Their
names, and nothing else, are saved now and then, and after a start they are loaded in the
background by the function that also serves a miss.
"""

from __future__ import annotations

import asyncio
import contextlib
import heapq
import json
import os
import tempfile
import threading
import time
from collections.abc import Awaitable, Callable
from typing import Any, Self

_LONGEST_KEY = 1000
_FORMAT = 1


def read_keys(path: str | os.PathLike[str], limit: int) -> list[str]:
    """The first ``limit`` keys of a saved list. A missing or damaged file is an empty list."""
    largest = limit * (12 * _LONGEST_KEY + 4) + 100  # more than write_keys can ever have written
    try:
        with open(path, "rb") as file:
            size = os.fstat(file.fileno()).st_size
            saved = json.loads(file.read(size)) if size <= largest else {}
        keys = saved["keys"] if saved["format"] == _FORMAT else []
    except (OSError, ValueError, LookupError, TypeError, RecursionError):
        return []
    if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys):
        return []
    return list(dict.fromkeys(keys))[:limit]


def write_keys(path: str | os.PathLike[str], keys: list[str]) -> None:
    """Replace the list in one step: a reader, or a crash, sees the old one or the new one."""
    folder, name = os.path.split(os.path.abspath(path))
    handle, temporary = tempfile.mkstemp(prefix=f"{name}.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="ascii") as file:
            json.dump({"format": _FORMAT, "keys": keys}, file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


class Prewarmer:
    """Remembers which keys are used and loads the most used ones after the next start.

    Call :meth:`used` for each request. ``load(key)`` is the function that also serves a miss, and
    puts its result into the cache itself. :meth:`start` returns at once; in the background at most
    ``max_keys`` keys are loaded, ``concurrency`` at a time and ``per_second`` in a second, each
    for at most ``load_timeout`` seconds. A key that fails is skipped. The list is saved every
    ``save_every`` seconds and on closing.

    For coroutines of one event loop; not thread-safe. Use it as ``async with``, which starts and
    closes it.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        load: Callable[[str], Awaitable[object]],
        *,
        max_keys: int = 200,
        concurrency: int = 4,
        per_second: float = 50.0,
        load_timeout: float = 30.0,
        save_every: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ) -> None:
        if max_keys < 1 or concurrency < 1:
            raise ValueError("max_keys and concurrency must be at least 1")
        if not (per_second > 0 and load_timeout > 0 and save_every > 0):
            raise ValueError("per_second, load_timeout and save_every must be above 0")
        self._path = path
        self._load = load
        self._max_keys = max_keys
        self._concurrency = concurrency
        self._pace = 1 / per_second
        self._load_timeout = load_timeout
        self._save_every = save_every
        self._clock = clock
        self._sleep = sleep
        self._uses: dict[str, int] = {}
        self._most_tracked = 10 * max_keys + 100
        self._list_read = False
        self._task: asyncio.Task[None] | None = None
        self._warm = asyncio.Event()
        self._writing = threading.Lock()
        self._saves = 0
        self._saved = 0
        #: How many keys were loaded after the start, and how many failed.
        self.loaded = 0
        self.failed = 0

    def used(self, key: str) -> None:
        """Count one use. Keys of more than 1000 characters are left out."""
        if len(key) > _LONGEST_KEY:
            return
        self._uses[key] = self._uses.get(key, 0) + 1
        if len(self._uses) > self._most_tracked:
            self._uses = {k: n // 2 for k, n in self._most_used(self._most_tracked // 2)}

    def start(self) -> None:
        """Begin to load the saved keys. Returns at once and never fails because of the list."""
        if self._task is not None:
            raise RuntimeError("already started")
        self._task = asyncio.get_running_loop().create_task(self._run())

    async def finished(self) -> None:
        """Wait until the saved keys are loaded, or loading was given up. For tests and logs."""
        await self._warm.wait()

    async def save(self) -> bool:
        """Write the list now. Returns whether that worked; a full disk is not an error here.

        Before the old list has been read nothing is written, so that it cannot be lost.
        """
        if not self._list_read or not self._uses:
            return False
        self._saves += 1
        keys = [key for key, _ in self._most_used(self._max_keys)]
        writing = asyncio.create_task(asyncio.to_thread(self._write, keys, self._saves))
        try:
            return await asyncio.shield(writing)
        except asyncio.CancelledError:
            await asyncio.wait({writing})  # leave no thread behind that still writes
            raise

    async def aclose(self) -> None:
        """Stop loading and save the list. May be called more than once."""
        if self._task is None:
            return
        if not self._task.done():
            self._task.cancel()
            await asyncio.wait({self._task})
        self._warm.set()
        await self.save()

    async def __aenter__(self) -> Self:
        self.start()
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def _run(self) -> None:
        keys = await asyncio.to_thread(read_keys, self._path, self._max_keys)
        for key in keys:  # behind everything that is used now, but not lost by a quick restart
            self._uses.setdefault(key, 0)
        self._list_read = True
        await self._load_all(keys)
        self._warm.set()
        while True:
            await self._sleep(self._save_every)
            await self.save()
            # Newer uses count more, and a key that is not used any more soon drops out.
            self._uses = {key: count // 2 for key, count in self._uses.items() if count}

    async def _load_all(self, keys: list[str]) -> None:
        waiting = iter(keys)
        turn = self._clock()

        async def worker() -> None:
            nonlocal turn
            for key in waiting:
                now = self._clock()
                mine = max(turn, now)
                turn = mine + self._pace
                if mine > now:
                    await self._sleep(mine - now)
                try:
                    async with asyncio.timeout(self._load_timeout):
                        await self._load(key)
                    self.loaded += 1
                except Exception:
                    self.failed += 1
                    if not self._uses.get(key):  # not asked for since: do not carry it on
                        self._uses.pop(key, None)

        async with asyncio.TaskGroup() as group:
            for _ in range(min(self._concurrency, len(keys))):
                group.create_task(worker())

    def _most_used(self, count: int) -> list[tuple[str, int]]:
        return heapq.nlargest(count, self._uses.items(), key=lambda item: item[1])

    def _write(self, keys: list[str], number: int) -> bool:
        with self._writing:
            if number < self._saved:  # a newer list is already there
                return True
            try:
                write_keys(self._path, keys)
            except OSError:
                return False
            self._saved = number
            return True
