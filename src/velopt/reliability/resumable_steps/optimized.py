"""A long job as a list of steps whose results are kept, so that a restart does not start over.

After every step its result is written to the disk before the next step begins. Whoever runs the job
again gets the last result and goes on from there. A crash costs at most the step it happened in.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from collections.abc import Callable, Sequence
from types import TracebackType
from typing import Any

Step = tuple[str, Callable[[Any], Any]]

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS step_log (job TEXT PRIMARY KEY, input TEXT NOT NULL,"
    " done TEXT NOT NULL, state TEXT NOT NULL, attempts INTEGER NOT NULL) WITHOUT ROWID"
)


class PlanChanged(ValueError):
    """The stored progress does not belong to these steps or this input."""


class TooManyAttempts(Exception):
    """The same step was begun as often as allowed and never finished."""


class StepLog:
    """Progress of any number of jobs in one SQLite file.

    A step may run again if the process dies between its end and the write that follows, so every
    step must be repeatable. ``max_attempts`` limits how often one and the same step is begun; a
    finished step resets the count, so a job that advances is never given up.

    Use one ``StepLog`` per thread, and let only one worker run a job at a time.
    """

    def __init__(self, path: str | os.PathLike[str], *, max_attempts: int = 5) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self.max_attempts = max_attempts
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None)
        try:
            _write_ahead(self._db)
            self._db.execute(_SCHEMA)
        except BaseException:
            self._db.close()
            raise

    def run(self, job: str, steps: Sequence[Step], state: Any = None) -> Any:
        """Run the steps that are not done yet and return the result of the last one.

        A step is a name and a function that gets the result of the step before it; the first one
        gets ``state``. Results are JSON and are handed on as JSON reads them, so a job that was
        interrupted sees exactly the same values as one that was not. A job that is complete
        returns its result again without running anything.

        Raises :class:`PlanChanged` if the finished steps are not the beginning of ``steps`` or the
        job was begun with another ``state``, and :class:`TooManyAttempts` if a step was begun too
        often. What a step raises is passed on; the job can be run again.
        """
        names = [name for name, _ in steps]
        if len(set(names)) != len(names):
            raise ValueError("the names of the steps must differ")
        done, body, attempts = self._open(job, json.dumps(state))
        if done != names[: len(done)]:
            raise PlanChanged(f"{job}: {done} are done, which is not how {names} begins")
        for name, step in steps[len(done) :]:
            if attempts >= self.max_attempts:
                raise TooManyAttempts(f"{job}: {name!r} was begun {attempts} times")
            self._save(job, done, done, body, attempts + 1)
            # A fresh copy: whatever a failed attempt did to its state cannot reach the next one.
            body = json.dumps(step(json.loads(body)))
            attempts = 0
            self._save(job, done, [*done, name], body, attempts)
            done = [*done, name]
        return json.loads(body)

    def done(self, job: str) -> list[str]:
        """The names of the finished steps; empty for an unknown job."""
        row = self._db.execute("SELECT done FROM step_log WHERE job = ?", (job,)).fetchone()
        return [] if row is None else json.loads(row[0])

    def forget(self, job: str) -> None:
        """Delete the progress, when the result is safe elsewhere or the job must start over."""
        self._db.execute("DELETE FROM step_log WHERE job = ?", (job,))

    def _open(self, job: str, body: str) -> tuple[list[str], str, int]:
        given = hashlib.sha256(body.encode()).hexdigest()
        self._db.execute(
            "INSERT OR IGNORE INTO step_log VALUES (?, ?, '[]', ?, 0)", (job, given, body)
        )
        stored, done, state, attempts = self._db.execute(
            "SELECT input, done, state, attempts FROM step_log WHERE job = ?", (job,)
        ).fetchone()
        if stored != given:
            raise PlanChanged(f"{job} was begun with another state")
        return json.loads(done), state, attempts

    def _save(self, job: str, before: list[str], done: list[str], body: str, attempts: int) -> None:
        changed = self._db.execute(
            "UPDATE step_log SET done = ?, state = ?, attempts = ? WHERE job = ? AND done = ?",
            (json.dumps(done), body, attempts, job, json.dumps(before)),
        )
        if changed.rowcount == 0:
            raise RuntimeError(f"{job} was changed by another worker")

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> StepLog:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()


def _write_ahead(db: sqlite3.Connection) -> None:
    """Let commits append to a log: one flush to the disk each instead of several.

    Two processes that switch a new file at the same moment get "busy" at once, without the usual
    waiting, so the waiting is done here.
    """
    deadline = time.monotonic() + 30
    while True:
        try:
            db.execute("PRAGMA journal_mode = WAL")
            return
        except sqlite3.OperationalError as error:
            busy = error.sqlite_errorcode & 0xFF == sqlite3.SQLITE_BUSY
            if not busy or time.monotonic() >= deadline:
                raise
        time.sleep(0.01)
