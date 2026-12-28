"""A ledger in which every request appears, also those that never finish.

A log line at the end of a request says nothing about requests that were cancelled, timed out, or
ended with the process, although they have cost as much. Here an entry is written when the work
starts. Whatever ends the work closes the entry, once, with an outcome; what nobody closes stays
open and is found at the next start.
"""

from __future__ import annotations

import asyncio
import os
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from types import TracebackType
from typing import Literal, Self, get_args

LedgerOutcome = Literal["done", "failed", "abandoned", "cut"]


@dataclass(frozen=True)
class LedgerTotal:
    entries: int
    cost: float


@dataclass(frozen=True)
class StillRunning:
    """Work that is not finished, and the part of it for which nobody waits any more."""

    entries: int
    without_caller: int


class OutcomeLedger:
    """Entries in an SQLite file, which several processes may share.

    ``instance`` names the process; no two living ones may have the same name, and one that is
    started again keeps its name. Entries that its earlier life left open are closed as ``cut``
    when the ledger is made; ``found_open`` lists what they were for.

    ``clock`` gives the time of day for the stamps, ``timer`` the seconds for durations. Methods
    are thread-safe, make one short write each, and raise ``sqlite3.Error`` if the file cannot be
    used for ``timeout`` seconds.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        instance: str,
        clock: Callable[[], float] = time.time,
        timer: Callable[[], float] = time.monotonic,
        timeout: float = 5.0,
    ) -> None:
        self.instance, self._clock, self._timer = instance, clock, timer
        self._lock = threading.Lock()
        self._db = sqlite3.connect(
            path, timeout=timeout, isolation_level=None, check_same_thread=False
        )
        with suppress(sqlite3.OperationalError):  # another process does the same just now
            self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS ledger (id INTEGER PRIMARY KEY, instance TEXT NOT NULL,"
            " what TEXT NOT NULL, opened_at REAL NOT NULL, closed_at REAL, seconds REAL,"
            " outcome TEXT, error TEXT, cost REAL NOT NULL DEFAULT 0,"
            " caller_left INTEGER NOT NULL DEFAULT 0)"
        )
        self._db.execute(
            "CREATE INDEX IF NOT EXISTS ledger_open ON ledger (instance) WHERE outcome IS NULL"
        )
        rows = self._write(
            "UPDATE ledger SET outcome = 'cut', closed_at = ?, error = 'found open at the start'"
            " WHERE outcome IS NULL AND instance = ? RETURNING what",
            clock(),
            instance,
        )
        self.found_open: tuple[str, ...] = tuple(what for (what,) in rows)

    def open(self, what: str) -> LedgerEntry:
        """Book the start of some work. Use the entry in a ``with`` block around all of it."""
        ((number,),) = self._write(
            "INSERT INTO ledger (instance, what, opened_at) VALUES (?, ?, ?) RETURNING id",
            self.instance,
            what,
            self._clock(),
        )
        return LedgerEntry(self, number, self._timer())

    def running(self) -> StillRunning:
        """The gauge, over all instances. A dead one counts until it is started again."""
        ((entries, left),) = self._write(
            "SELECT count(*), coalesce(sum(caller_left), 0) FROM ledger WHERE outcome IS NULL"
        )
        return StillRunning(entries, left)

    def totals(self, since: float = 0.0) -> dict[str, LedgerTotal]:
        """Number and cost by outcome of the work that started at ``since`` or later.

        Work that still runs is under ``"open"``, so the sum is all that was started.
        """
        rows = self._write(
            "SELECT coalesce(outcome, 'open'), count(*), sum(cost) FROM ledger"
            " WHERE opened_at >= ? GROUP BY 1",
            since,
        )
        return {outcome: LedgerTotal(entries, cost) for outcome, entries, cost in rows}

    def forget(self, before: float) -> int:
        """Delete closed entries that were opened earlier. Returns how many."""
        return len(
            self._write(
                "DELETE FROM ledger WHERE outcome IS NOT NULL AND opened_at < ? RETURNING id",
                before,
            )
        )

    def close(self) -> None:
        """Close the file. Entries that are open stay so."""
        with self._lock:
            self._db.close()

    def _write(self, statement: str, *values: object) -> list[tuple]:
        with self._lock:
            return self._db.execute(statement, values).fetchall()


class LedgerEntry:
    """One piece of work. The end of the ``with`` block closes it with what has happened:

    ``done``, ``abandoned`` if it was cancelled, its generator was closed early, or the caller had
    left before, ``cut`` for ``TimeoutError``, ``KeyboardInterrupt`` and ``SystemExit``, and
    ``failed`` for any other exception. Exceptions pass through.
    """

    def __init__(self, ledger: OutcomeLedger, number: int, started: float) -> None:
        self.number = number
        self._ledger, self._started = ledger, started
        self._left = False

    def add_cost(self, amount: float) -> None:
        """Book cost as soon as it arises. Possible also after the entry was closed."""
        self._ledger._write("UPDATE ledger SET cost = cost + ? WHERE id = ?", amount, self.number)

    def caller_left(self) -> None:
        """Nobody waits for the result any more, but the work goes on."""
        self._left = True
        self._ledger._write("UPDATE ledger SET caller_left = 1 WHERE id = ?", self.number)

    def close(self, outcome: LedgerOutcome, error: str | None = None) -> bool:
        """Close the entry yourself. Only the first close counts: returns whether this was it."""
        if outcome not in get_args(LedgerOutcome):
            raise ValueError(f"outcome must be one of {', '.join(get_args(LedgerOutcome))}")
        ledger = self._ledger
        changed = ledger._write(
            "UPDATE ledger SET outcome = ?, error = ?, closed_at = ?, seconds = ?"
            " WHERE id = ? AND outcome IS NULL RETURNING id",
            outcome,
            error,
            ledger._clock(),
            ledger._timer() - self._started,
            self.number,
        )
        return bool(changed)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        outcome: LedgerOutcome = "done"
        if self._left or isinstance(error, asyncio.CancelledError | GeneratorExit):
            outcome = "abandoned"
        elif isinstance(error, TimeoutError | KeyboardInterrupt | SystemExit):
            outcome = "cut"
        elif error is not None:
            outcome = "failed"
        try:
            self.close(outcome, None if error is None else f"{type(error).__name__}: {error}"[:500])
        except sqlite3.Error:
            # The entry stays open and will be found. What has happened to the work matters more.
            if error is None:
                raise
