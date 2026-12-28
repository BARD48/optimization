"""One lock for each key in use, made when somebody needs it and gone when nobody does.

One global lock makes work on unrelated keys wait for each other. A dictionary of locks that is
never emptied grows with every key ever seen. Here a key is in the table exactly while its lock is
held, with the callers that wait for it in a queue; the holder passes the lock to the first of them.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import AsyncIterator, Hashable, Iterator
from contextlib import asynccontextmanager, contextmanager
from threading import Lock


class KeyedLock:
    """Locks by key for threads. Waiting callers of a key get it in the order they asked.

    Not reentrant: a thread that asks for a key it already holds waits for itself. ``len()`` is the
    number of keys held now.
    """

    def __init__(self) -> None:
        self._guard = Lock()
        # Key -> waiting callers, each with a lock of its own that is released to let it go on.
        self._lines: dict[Hashable, OrderedDict[Lock, None]] = {}

    def __len__(self) -> int:
        return len(self._lines)

    @contextmanager
    def hold(self, key: Hashable, timeout: float | None = None) -> Iterator[None]:
        """Hold ``key`` for a ``with`` block. Raises ``TimeoutError`` after ``timeout`` seconds."""
        if not self.acquire(key, timeout):
            raise TimeoutError(f"no lock for {key!r} within {timeout} s")
        try:
            yield
        finally:
            self.release(key)

    def acquire(self, key: Hashable, timeout: float | None = None) -> bool:
        """Wait for ``key``; ``False`` if ``timeout`` seconds were not enough."""
        if timeout is not None and timeout < 0:
            raise ValueError("timeout must not be negative")
        with self._guard:
            line = self._lines.get(key)
            if line is None:
                self._lines[key] = OrderedDict()
                return True
            turn = Lock()
            turn.acquire()
            line[turn] = None
        try:
            if turn.acquire(timeout=-1 if timeout is None else timeout):
                return True
        except BaseException:  # an interrupt from the keyboard, for example
            if not self._leave(line, turn):
                self.release(key)
            raise
        return not self._leave(line, turn)

    def release(self, key: Hashable) -> None:
        """Pass ``key`` to its first waiting caller, or forget it. Any thread may call this."""
        with self._guard:
            line = self._lines.get(key)
            if line is None:
                raise RuntimeError(f"{key!r} is not held")
            if line:
                line.popitem(last=False)[0].release()
            else:
                del self._lines[key]

    def _leave(self, line: OrderedDict[Lock, None], turn: Lock) -> bool:
        """Stop waiting. ``False`` if the lock was handed over at the last moment."""
        with self._guard:
            waiting = turn in line
            line.pop(turn, None)
            return waiting


class AsyncKeyedLock:
    """Locks by key for the tasks of one event loop, in the order they asked. Not reentrant.

    A task that is cancelled while it waits leaves the queue; if the lock was just handed to it, it
    passes the lock on. Use ``asyncio.timeout`` for a limit in time.
    """

    def __init__(self) -> None:
        self._lines: dict[Hashable, OrderedDict[asyncio.Future[None], None]] = {}

    def __len__(self) -> int:
        return len(self._lines)

    @asynccontextmanager
    async def hold(self, key: Hashable) -> AsyncIterator[None]:
        """Hold ``key`` for an ``async with`` block."""
        await self.acquire(key)
        try:
            yield
        finally:
            self.release(key)

    async def acquire(self, key: Hashable) -> None:
        """Wait for ``key``."""
        line = self._lines.get(key)
        if line is None:
            self._lines[key] = OrderedDict()
            return
        turn: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        line[turn] = None
        try:
            await turn
        except BaseException:
            if turn.done() and not turn.cancelled():
                self.release(key)  # it was ours already, and nobody is here to use it
            else:
                line.pop(turn, None)
            raise

    def release(self, key: Hashable) -> None:
        """Pass ``key`` to its first waiting task, or forget it."""
        line = self._lines.get(key)
        if line is None:
            raise RuntimeError(f"{key!r} is not held")
        while line:
            turn, _ = line.popitem(last=False)
            if not turn.done():  # done here means cancelled: its task has yet to notice
                turn.set_result(None)
                return
        del self._lines[key]
