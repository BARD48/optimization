"""Refuse work at the door, not in the middle.

A job of several steps takes a slot for each of them. If all steps share one bounded queue, a full
queue refuses the third step of a job whose first two are already paid for, and that work is thrown
away. Here the bound is on jobs, and it is checked once, when a job arrives. Later steps of a job
that was let in always get a place in line, and they go first, so that jobs are finished rather
than begun.
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Self

_Line = OrderedDict["asyncio.Future[None]", None]


class GateFull(Exception):
    """As many jobs as allowed are already in. Nothing was begun; try later."""


class AdmissionGate:
    """At most ``slots`` steps run and at most ``max_jobs`` jobs are in, for one event loop.

    Later steps go before first steps, but while new jobs wait, at least every ``new_every``-th
    free slot is given to one of them. Within each of the two lines, first come is first served.

    A job has one step at a time, so no more than ``max_jobs`` steps can ever wait. For the tasks
    of one event loop; not thread-safe.
    """

    def __init__(self, slots: int, max_jobs: int, *, new_every: int = 4) -> None:
        if slots < 1 or max_jobs < slots:
            raise ValueError("slots must be at least 1 and max_jobs at least slots")
        if new_every < 1:
            raise ValueError("new_every must be at least 1")
        self._free = slots
        self._max_jobs = max_jobs
        self._new_every = new_every
        self._jobs = 0
        self._first: _Line = OrderedDict()
        self._later: _Line = OrderedDict()
        self._passed = 0  # slots given to later steps while the same new jobs waited

    @property
    def jobs(self) -> int:
        """Jobs that are in: waiting, running or between two steps."""
        return self._jobs

    @property
    def waiting(self) -> tuple[int, int]:
        """How many first steps and how many later steps wait for a slot."""
        return len(self._first), len(self._later)

    def admit(self) -> Admission:
        """Let a job in. Use the result as a context manager; leaving it makes room for another.

        Raises :class:`GateFull` at once when ``max_jobs`` are in.
        """
        if self._jobs >= self._max_jobs:
            raise GateFull(f"{self._max_jobs} jobs are in")
        self._jobs += 1
        return Admission(self)

    async def _enter(self, line: _Line) -> None:
        turn: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        line[turn] = None
        self._hand_out()
        try:
            await turn
        except asyncio.CancelledError:
            if turn.cancelled():
                line.pop(turn, None)
            else:
                self._leave()  # the slot came together with the cancellation
            raise

    def _leave(self) -> None:
        self._free += 1
        self._hand_out()

    def _hand_out(self) -> None:
        while self._free and (self._first or self._later):
            new = not self._later or (self._first and self._passed >= self._new_every - 1)
            turn, _ = (self._first if new else self._later).popitem(last=False)
            if turn.done():
                continue  # cancelled, and its task has not run since
            self._passed = 0 if new or not self._first else self._passed + 1
            self._free -= 1
            turn.set_result(None)


class Admission:
    """The place of one job in the gate. Made by :meth:`AdmissionGate.admit`."""

    def __init__(self, gate: AdmissionGate) -> None:
        self._gate = gate
        self._begun = self._busy = self._closed = False

    @asynccontextmanager
    async def step(self) -> AsyncIterator[None]:
        """Hold a slot for an ``async with`` block. Waits for one; never refused. Safe to cancel.

        Raises ``RuntimeError`` if the job has left, or has another step at the same time: that
        would let the number of waiting steps grow without a bound.
        """
        if self._closed or self._busy:
            raise RuntimeError("the job has left" if self._closed else "one step at a time")
        self._busy = True
        try:
            await self._gate._enter(self._gate._later if self._begun else self._gate._first)
            self._begun = True
            try:
                yield
            finally:
                self._gate._leave()
        finally:
            self._busy = False

    def close(self) -> None:
        """Leave the gate. More than once does no harm."""
        if not self._closed:
            self._closed = True
            self._gate._jobs -= 1

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
