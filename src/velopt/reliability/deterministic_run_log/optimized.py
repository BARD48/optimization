"""An answer that is written while it is read, and that outlives the connection of its reader.

The producer appends to a log in an SQLite file and knows nothing of readers. A reader says from
which position on it wants the text; the position is the number of characters it already has, so it
means the same for every reader and after every interruption, however the text was cut into pieces.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from collections.abc import Callable, Generator
from dataclasses import dataclass

_TABLES = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, state TEXT NOT NULL, beat REAL NOT NULL,
    first INTEGER NOT NULL, length INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pieces (
    run TEXT NOT NULL, start INTEGER NOT NULL, "end" INTEGER NOT NULL, text TEXT NOT NULL,
    PRIMARY KEY (run, start)) WITHOUT ROWID;
"""


class UnknownRun(LookupError):
    """No such run: it was never started, or it has expired."""


class PositionGone(LookupError):
    """The text at this position was dropped because the run grew above ``max_chars``."""


@dataclass(frozen=True, slots=True)
class RunPart:
    text: str
    position: int  #: where to go on: ask for this next time
    #: ``running``, ``finished``, ``failed``, or ``lost`` when the producer has gone silent.
    state: str

    @property
    def ended(self) -> bool:
        return self.state != "running"


class ResumableLog:
    """Runs in one SQLite file, shared by all processes of a machine.

    ``max_chars`` bounds one run; beyond it, its oldest pieces are dropped. ``keep_seconds`` after
    its last sign of life, a run is deleted. ``lost_after`` seconds without a sign of life, a run
    that has not ended is reported as ``lost``.

    Thread-safe. Errors of the file reach readers as ``sqlite3.Error``; for writers see
    :class:`RunWriter`.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        max_chars: int = 1_000_000,
        keep_seconds: float = 3600.0,
        lost_after: float = 30.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if max_chars < 1 or keep_seconds <= 0 or lost_after <= 0:
            raise ValueError("max_chars, keep_seconds and lost_after must be above 0")
        self._max_chars, self._keep, self._lost_after = max_chars, keep_seconds, lost_after
        self._clock = clock
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, timeout=1, isolation_level=None, check_same_thread=False)
        try:
            # Appends do not wait for the disk each time. A loss of power may cost the last ones.
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=NORMAL")
            self._db.executescript(_TABLES)
        except BaseException:
            self._db.close()
            raise

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def __enter__(self) -> ResumableLog:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def start(self, run: str, *, piece_chars: int = 200, piece_seconds: float = 0.2) -> RunWriter:
        """Begin a run and delete expired ones. ``ValueError`` if the run exists already.

        The writer collects text until it has ``piece_chars`` characters or its oldest character has
        waited for ``piece_seconds``, and then appends it as one piece.
        """
        if piece_chars < 1 or piece_seconds < 0:
            raise ValueError("piece_chars must be at least 1 and piece_seconds not negative")
        now = self._clock()
        with self._lock, _transaction(self._db) as db:
            expired = "SELECT id FROM runs WHERE beat < ?"
            db.execute(f"DELETE FROM pieces WHERE run IN ({expired})", (now - self._keep,))
            db.execute("DELETE FROM runs WHERE beat < ?", (now - self._keep,))
            try:
                db.execute("INSERT INTO runs VALUES (?, 'running', ?, 0, 0)", (run, now))
            except sqlite3.IntegrityError:
                raise ValueError(f"run {run!r} exists already") from None
        return RunWriter(self, run, piece_chars, piece_seconds)

    def read(self, run: str, position: int = 0) -> RunPart:
        """Everything from ``position`` on that is there now. Does not wait.

        Raises :class:`UnknownRun`, :class:`PositionGone`, or ``ValueError`` for a position that the
        run has not reached.
        """
        with self._lock, _transaction(self._db, "DEFERRED") as db:
            row = db.execute(
                "SELECT state, beat, first, length FROM runs WHERE id = ?", (run,)
            ).fetchone()
            now = self._clock()
            if row is None or row[1] < now - self._keep:
                raise UnknownRun(run)
            state, beat, first, length = row
            if not 0 <= position <= length:
                raise ValueError(f"position {position} is outside of 0 to {length}")
            if position < first:
                raise PositionGone(f"the text begins at {first} now")
            pieces = db.execute(
                'SELECT start, text FROM pieces WHERE run = ? AND "end" > ? ORDER BY start',
                (run, position),
            ).fetchall()
        if state == "running" and now - beat > self._lost_after:
            state = "lost"
        text = "".join(piece for _, piece in pieces)
        if pieces:
            text = text[position - pieces[0][0] :]
        return RunPart(text, length, state)

    def follow(
        self,
        run: str,
        position: int = 0,
        *,
        poll: float = 0.1,
        sleep: Callable[[float], object] = time.sleep,
    ) -> Generator[RunPart, None, None]:
        """Parts as they appear, until the run has ended. The last part has ``ended`` set.

        Leave the loop at any time, and go on later with the ``position`` of the last part.
        """
        while True:
            part = self.read(run, position)
            if part.text or part.ended:
                yield part
            if part.ended:
                return
            position = part.position
            sleep(poll)

    def _append(self, run: str, start: int, text: str, state: str) -> None:
        """Store ``text`` at ``start``, note the sign of life, and drop what is too old."""
        end = start + len(text)
        first = max(0, end - self._max_chars)
        with self._lock, _transaction(self._db) as db:
            known = db.execute(
                "UPDATE runs SET state = ?, beat = ?, first = ?, length = ? WHERE id = ?",
                (state, self._clock(), first, end, run),
            ).rowcount
            if not known:
                raise UnknownRun(run)
            if text:
                start = max(start, first)
                values = (run, start, end, text[-(end - start) :])
                db.execute("INSERT INTO pieces VALUES (?, ?, ?, ?)", values)
            if first:
                db.execute('DELETE FROM pieces WHERE run = ? AND "end" <= ?', (run, first))


class RunWriter:
    """The producer's side. Use as a context manager: an exception marks the run as ``failed``.

    A log that cannot be written never stops the producer: no method raises for it. The text is
    kept and appended by a later attempt, at most one in ``lost_after / 5`` seconds, as long as no
    more than ``max_chars`` are waiting. After that, or when the run has expired, the log is given
    up and readers will find the run ``lost``. ``broken`` holds the error of the last attempt, or
    ``None`` when all is well.

    One thread at a time. Call ``beat`` while nothing is written for a while, more often than
    ``lost_after``.
    """

    def __init__(self, log: ResumableLog, run: str, piece_chars: int, piece_seconds: float) -> None:
        self._log, self._run = log, run
        self._piece_chars, self._piece_seconds = piece_chars, piece_seconds
        self._waiting: list[str] = []
        self._size = self._stored = 0
        self._oldest = self._retry_at = 0.0
        self._given_up = False
        self._ended = False
        self.broken: Exception | None = None

    def write(self, text: str) -> None:
        if self._ended:
            raise ValueError("the run has ended")
        if not text or self._given_up:
            return
        now = self._log._clock()
        if not self._waiting:
            self._oldest = now
        self._waiting.append(text)
        self._size += len(text)
        if self._size >= self._piece_chars or now - self._oldest >= self._piece_seconds:
            self._try("running", now)

    def beat(self) -> None:
        """Say that the producer is alive, and store what is waiting."""
        if not self._ended and not self._given_up:
            self._try("running", self._log._clock())

    def finish(self) -> None:
        """Store the rest and mark the run as finished. Does nothing the second time."""
        self._end("finished")

    def fail(self) -> None:
        """Store the rest and mark the run as failed."""
        self._end("failed")

    def __enter__(self) -> RunWriter:
        return self

    def __exit__(self, kind: type[BaseException] | None, *exc: object) -> None:
        self._end("finished" if kind is None else "failed")

    def _end(self, state: str) -> None:
        if not self._ended:
            self._ended = True
            if not self._given_up:
                self._flush(state)

    def _try(self, state: str, now: float) -> None:
        # A locked file makes each attempt wait, so do not let every write make one.
        if self.broken is None or now >= self._retry_at or self._size > self._log._max_chars:
            self._flush(state)

    def _flush(self, state: str) -> None:
        text = "".join(self._waiting)
        try:
            self._log._append(self._run, self._stored, text, state)
        except (sqlite3.Error, UnknownRun, UnicodeEncodeError) as error:
            self.broken = error.with_traceback(None)
            self._retry_at = self._log._clock() + self._log._lost_after / 5
            self._waiting = [text] if text else []
            hopeless = not isinstance(error, sqlite3.Error)
            if hopeless or self._size > self._log._max_chars:
                self._waiting, self._given_up = [], True
            return
        self._stored += len(text)
        self._waiting, self._size, self.broken = [], 0, None


class _transaction:
    def __init__(self, db: sqlite3.Connection, kind: str = "IMMEDIATE") -> None:
        self._db, self._kind = db, kind

    def __enter__(self) -> sqlite3.Connection:
        self._db.execute(f"BEGIN {self._kind}")
        return self._db

    def __exit__(self, kind: type[BaseException] | None, *exc: object) -> None:
        try:
            if kind is None:
                self._db.execute("COMMIT")
        finally:
            if self._db.in_transaction:  # an error inside, or a failed commit
                self._db.execute("ROLLBACK")
