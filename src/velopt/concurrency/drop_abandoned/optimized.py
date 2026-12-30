"""A queue that forgets work whose caller has left.

Under load callers give up, but what they asked for stays queued, and the workers spend their time
on answers that nobody reads. That makes the next callers wait longer, so they give up too. Here a
caller that leaves takes its entry along, and the place is free at that moment.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, replace
from queue import Empty, Full
from threading import Condition
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class Counts:
    """What became of the entries so far. ``kept`` were given up by their callers and run anyway."""

    taken: int = 0
    abandoned: int = 0
    kept: int = 0


@dataclass
class _Entry(Generic[T]):
    item: T
    keep: bool
    left: bool = False  # its caller has left, and it is kept all the same


class AbandonableQueue(Generic[T]):
    """First in, first out, with at most ``max_waiting`` entries, for any number of threads.

    ``put`` returns a ticket. A caller that no longer wants the result calls ``abandon(ticket)``;
    unless a worker has already taken the entry, it is removed in O(1) and never reaches one. Work
    that must be done even if nobody waits for the answer (a payment, a write) is put in with
    ``keep=True``.

    ``put`` and ``abandon`` never block, so an event loop may call them as well.
    """

    def __init__(self, max_waiting: int) -> None:
        if max_waiting < 1:
            raise ValueError("max_waiting must be at least 1")
        self._max_waiting = max_waiting
        self._filled = Condition()  # guards everything below
        self._entries: OrderedDict[int, _Entry[T]] = OrderedDict()
        self._tickets = 0
        self._counts = Counts()

    def __len__(self) -> int:
        return len(self._entries)

    @property
    def counts(self) -> Counts:
        return self._counts

    def put(self, item: T, *, keep: bool = False) -> int:
        """Add ``item`` and return its ticket. Raises ``queue.Full`` when no place is free."""
        with self._filled:
            if len(self._entries) >= self._max_waiting:
                raise Full(f"{self._max_waiting} entries wait already")
            self._tickets += 1
            self._entries[self._tickets] = _Entry(item, keep)
            self._filled.notify()
            return self._tickets

    def abandon(self, ticket: int) -> bool:
        """Say that nobody waits for this entry any more. ``True`` if it will not be run.

        ``False`` if it runs or has run already, was abandoned before, or is to be kept.
        """
        with self._filled:
            entry = self._entries.get(ticket)
            if entry is None or entry.left:
                return False
            if entry.keep:
                entry.left = True
                self._counts = replace(self._counts, kept=self._counts.kept + 1)
                return False
            del self._entries[ticket]
            self._counts = replace(self._counts, abandoned=self._counts.abandoned + 1)
            return True

    def get(self, timeout: float | None = None) -> T:
        """Take the oldest entry, waiting up to ``timeout`` seconds for one, or for ever.

        Raises ``queue.Empty`` when the time is over. ``timeout=0`` does not wait.
        """
        with self._filled:
            if not self._filled.wait_for(lambda: bool(self._entries), timeout):
                raise Empty
            _, entry = self._entries.popitem(last=False)
            self._counts = replace(self._counts, taken=self._counts.taken + 1)
            return entry.item
