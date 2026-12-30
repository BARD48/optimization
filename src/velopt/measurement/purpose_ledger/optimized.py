"""Book every costly call under its purpose: who caused how many, how much and how slowly.

The bill of a paid service shows one total. Which step of the program caused it, whether the retries
are to blame or one forgotten helper, nobody can say. Here the code that knows *why* names the
purpose, the code that makes the call reports sizes and times, and the two find each other through
the context. Only numbers are kept, never what was sent, and only for a limited number of purposes.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, fields

UNNAMED, OTHER = "(unnamed)", "(other)"
_LONGEST_NAME = 80


@dataclass(frozen=True)
class PurposeTotals:
    """Sums over finished calls. Sizes are in whatever unit you report: bytes, tokens, rows."""

    calls: int = 0
    failed: int = 0
    retries: int = 0
    sent: int = 0
    received: int = 0
    seconds: float = 0.0
    answered: int = 0  #: calls that received anything
    first_output_seconds: float = 0.0  #: their times until the first output, added up

    def __add__(self, other: PurposeTotals) -> PurposeTotals:
        names = [field.name for field in fields(self)]
        return PurposeTotals(*(getattr(self, name) + getattr(other, name) for name in names))

    @property
    def mean_first_output(self) -> float | None:
        """Seconds until the first output, or ``None`` if no call received any."""
        return self.first_output_seconds / self.answered if self.answered else None


class OpenCall:
    """A call in progress. Belongs to the thread or task that makes it."""

    def __init__(self, sent: int, clock: Callable[[], float]) -> None:
        self._each, self._clock = sent, clock
        self._start = clock()
        self._first: float | None = None
        self._sent, self._received, self._retries = sent, 0, 0

    def received(self, size: int) -> None:
        """Report output. The first one that is not empty stops the time to the first output."""
        if size and self._first is None:
            self._first = self._clock() - self._start
        self._received += size

    def retry(self) -> None:
        """Report that the request is sent once more, with the same size."""
        self._retries += 1
        self._sent += self._each

    def _close(self, failed: bool) -> PurposeTotals:
        return PurposeTotals(
            calls=1,
            failed=int(failed),
            retries=self._retries,
            sent=self._sent,
            received=self._received,
            seconds=self._clock() - self._start,
            answered=int(self._first is not None),
            first_output_seconds=self._first or 0.0,
        )


class PurposeLedger:
    """``with ledger.purpose("rank"):`` around the step, ``with ledger.call(size)`` at the call.

    Purposes nest: a call in ``rank`` inside of ``answer`` is booked under ``answer > rank`` and
    nowhere else, so that the entries add up to the total. Calls without a purpose go to
    ``(unnamed)``. After ``max_purposes`` different ones, new ones are booked under ``(other)``.

    One ledger serves all threads and tasks. The purpose belongs to the context: tasks inherit it,
    threads started by hand do not.
    """

    def __init__(
        self, *, max_purposes: int = 100, clock: Callable[[], float] = time.perf_counter
    ) -> None:
        if max_purposes < 1:
            raise ValueError("max_purposes must be at least 1")
        self._most, self._clock = max_purposes, clock
        self._path: ContextVar[tuple[str, ...]] = ContextVar("purpose", default=())
        self._booked: dict[str, PurposeTotals] = {}
        self._lock = threading.Lock()

    @contextmanager
    def purpose(self, name: str) -> Iterator[None]:
        """Name the purpose of all calls in the block. Use fixed names, not user input.

        Names are cut after 80 characters. A purpose directly inside of itself changes nothing.
        """
        path = self._path.get()
        name = name[:_LONGEST_NAME]
        token = self._path.set(path if path[-1:] == (name,) else (*path, name))
        try:
            yield
        finally:
            self._path.reset(token)

    @contextmanager
    def call(self, sent: int = 0) -> Iterator[OpenCall]:
        """Book one call when the block ends. An exception counts it as failed and goes on."""
        open_call = OpenCall(sent, self._clock)
        purpose = " > ".join(self._path.get()) or UNNAMED
        failed = True
        try:
            yield open_call
            failed = False
        finally:
            self._book(purpose, open_call._close(failed))

    def _book(self, purpose: str, entry: PurposeTotals) -> None:
        with self._lock:
            if purpose not in self._booked and len(self._booked.keys() - {OTHER}) >= self._most:
                purpose = OTHER
            self._booked[purpose] = self._booked.get(purpose, PurposeTotals()) + entry

    def totals(self) -> dict[str, PurposeTotals]:
        """A copy of all entries, the one with the largest volume first."""
        with self._lock:
            booked = list(self._booked.items())
        booked.sort(key=lambda item: (-(item[1].sent + item[1].received), item[0]))
        return dict(booked)

    def total(self) -> PurposeTotals:
        """The sum of all entries."""
        return sum(self.totals().values(), PurposeTotals())
