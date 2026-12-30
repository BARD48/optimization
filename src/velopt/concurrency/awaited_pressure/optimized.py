"""Counts who is waiting, and whether anybody waits for them in turn.

"Someone is waiting" is a good reason for a limiter to shrink the bulk work and for a job to step
aside. But bulk work waits as well: for a quota, a slot, a connection. With one counter it takes its
own waiting for a sign that people are held up, and slows itself down. So there are two counters
here, and only the first one is pressure.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock

#: One lock for all ledgers, because a promotion moves the waits of one piece of work in several.
_lock = Lock()


class BackgroundWork:
    """A piece of work that nobody waits for, until :meth:`promote` is called."""

    __slots__ = ("_awaited", "_waits")

    def __init__(self) -> None:
        self._awaited = False
        self._waits: Counter[WaitLedger] = Counter()

    @property
    def awaited(self) -> bool:
        return self._awaited

    def promote(self) -> None:
        """Somebody waits for this work now. Its present and future waits count as awaited.

        There is no way back. May be called from any thread, more than once, and after the end.
        """
        with _lock:
            self._awaited = True
            for ledger, waits in self._waits.items():
                ledger._unawaited -= waits
                ledger._awaited += waits
            self._waits.clear()


_current: ContextVar[BackgroundWork | None] = ContextVar("background_work", default=None)


@contextmanager
def background_work() -> Iterator[BackgroundWork]:
    """Everything in the block is work that nobody waits for.

    That includes tasks and ``asyncio.to_thread`` calls started in it, because they copy the
    context. A plain new thread does not.
    """
    work = BackgroundWork()
    token = _current.set(work)
    try:
        yield work
    finally:
        _current.reset(token)


class WaitLedger:
    """How many are waiting for one thing right now: a quota, a pool, a lane.

    Thread-safe, never waits itself, and independent of an event loop. Limiters and yielding jobs
    look at :attr:`awaited` only.
    """

    def __init__(self) -> None:
        self._awaited = 0
        self._unawaited = 0

    @property
    def awaited(self) -> int:
        """Waits that hold somebody up: a request, a user, or work that was promoted."""
        return self._awaited

    @property
    def unawaited(self) -> int:
        """Waits of background work. Good to look at, but no reason to slow anything down."""
        return self._unawaited

    @contextmanager
    def waiting(self, *, awaited: bool | None = None) -> Iterator[None]:
        """Put only the waiting itself into the block, not the work after it.

        Without ``awaited`` the surrounding :func:`background_work` decides, and outside of one the
        wait counts as awaited. ``awaited=True`` or ``False`` decides for this wait alone. The wait
        is taken off the books however the block ends.
        """
        with _lock:
            work = _current.get() if awaited is None else None
            background = awaited is False or (work is not None and not work._awaited)
            if background:
                self._unawaited += 1
                if work is not None:
                    work._waits[self] += 1
            else:
                self._awaited += 1
        try:
            yield
        finally:
            with _lock:
                if background and (work is None or not work._awaited):
                    self._unawaited -= 1
                    if work is not None:
                        work._waits[self] -= 1
                        if not work._waits[self]:
                            del work._waits[self]
                else:
                    self._awaited -= 1
