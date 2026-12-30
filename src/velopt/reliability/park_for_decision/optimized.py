"""Write down the step that needs a person's answer, end the run, and continue on the decision.

A run that waits keeps its connection, its place and its memory for as long as somebody takes to
answer, and a restart loses it. Here the step is stored ready to go: which action, the checked
inputs, who may decide and until when. A digest of all of it is shown to the person and has to come
back with the answer, so what runs is what was shown.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Self

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS parked (id TEXT PRIMARY KEY, action TEXT NOT NULL,"
    " inputs TEXT NOT NULL, deciders TEXT NOT NULL, expires_at REAL NOT NULL,"
    " digest TEXT NOT NULL, state TEXT NOT NULL, run_until REAL, token TEXT, result TEXT,"
    " error TEXT, decided_by TEXT) WITHOUT ROWID"
)


class DecisionError(Exception):
    """A decision was refused. Nothing ran."""


class NotEntitled(DecisionError):
    """This person may not see or decide this record."""


class NotWaiting(DecisionError):
    """The record was decided already, or is over. ``state`` says how."""

    def __init__(self, state: str) -> None:
        super().__init__(f"the record is not waiting, it is {state}")
        self.state = state


class ParkedExpired(DecisionError):
    """The time to decide is over."""


class StepChanged(DecisionError):
    """The step is not the one that was shown: its definition or its stored inputs differ."""


class StepFailed(Exception):
    """Raise this from a step to say that it failed and had no effect."""


@dataclass(frozen=True)
class Action:
    """What may be parked. Change ``definition`` whenever ``perform`` would do something else.

    ``check`` looks at the inputs before they are stored and raises if they are not acceptable.
    """

    perform: Callable[[Any], Any]
    definition: str
    check: Callable[[Any], object] | None = None


@dataclass(frozen=True)
class DecisionView:
    """What the person who decides is shown. ``digest`` goes back with the answer."""

    id: str
    action: str
    definition: str
    inputs: Any
    expires_at: float
    digest: str


@dataclass(frozen=True)
class ParkedRecord:
    """``state``: waiting, running, done, failed, unknown, rejected or expired."""

    id: str
    state: str
    result: Any = None
    error: str | None = None
    decided_by: str | None = None


def _digest(action: str, definition: str, inputs: str, deciders: str, expires_at: float) -> str:
    whole = json.dumps([action, definition, inputs, deciders, expires_at])
    return hashlib.sha256(whole.encode()).hexdigest()


class DecisionStore:
    """Parked steps in one SQLite file, shared by threads and processes of one machine.

    Every record is run at most once. A step whose end is not known (it raised something else than
    :class:`StepFailed`, or the process died during it) is ``unknown``: check the outside world, do
    not repeat blindly. A record still ``running`` after ``run_limit`` seconds is shown as unknown;
    if the step ends after all, its real result replaces that.

    The caller authenticates people; this class only compares the name with the list of deciders.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        actions: Mapping[str, Action],
        *,
        run_limit: float = 60.0,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not run_limit > 0:
            raise ValueError("run_limit must be positive")
        self._actions = dict(actions)
        self.run_limit = run_limit
        self._clock = clock
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        try:
            self._db.execute("PRAGMA journal_mode = WAL")
            self._db.execute(_SCHEMA)
        except BaseException:
            self._db.close()
            raise

    def park(
        self, action: str, inputs: Any, *, deciders: Collection[str], ttl: float
    ) -> DecisionView:
        """Store the step and return what to show. ``inputs`` must be JSON and pass the check.

        When this returns, the record is on the disk and the run may end.
        """
        if isinstance(deciders, str) or not deciders:
            raise ValueError("deciders must be a non-empty collection of names")
        if not ttl > 0:
            raise ValueError("ttl must be positive")
        known = self._actions[action]
        if known.check is not None:
            known.check(inputs)
        stored = json.dumps(inputs, sort_keys=True, allow_nan=False)
        who = json.dumps(sorted(set(deciders)))
        expires_at = self._clock() + ttl
        digest = _digest(action, known.definition, stored, who, expires_at)
        key = uuid.uuid4().hex
        with self._transaction() as db:
            db.execute(
                "INSERT INTO parked (id, action, inputs, deciders, expires_at, digest, state)"
                " VALUES (?, ?, ?, ?, ?, ?, 'waiting')",
                (key, action, stored, who, expires_at, digest),
            )
        return DecisionView(key, action, known.definition, json.loads(stored), expires_at, digest)

    def show(self, record_id: str, *, by: str) -> DecisionView:
        """The record for one who may decide it. Raises ``KeyError`` for an unknown id."""
        row = self._row(record_id)
        action, inputs, deciders, expires_at, digest, state = row
        if by not in json.loads(deciders):
            raise NotEntitled(f"{by!r} may not decide this")
        if state == "expired" or (state == "waiting" and self._clock() >= expires_at):
            raise ParkedExpired(f"record {record_id} has expired")
        if state != "waiting":
            raise NotWaiting(state)
        definition = self._unchanged(action, inputs, deciders, expires_at, digest)
        return DecisionView(record_id, action, definition, json.loads(inputs), expires_at, digest)

    def decide(self, record_id: str, *, by: str, approve: bool, digest: str) -> ParkedRecord:
        """Decide once. When approved, the step runs here, and its outcome is returned.

        Raises a :class:`DecisionError` when nothing ran, ``KeyError`` for an unknown id.
        """
        token = uuid.uuid4().hex
        expired = False
        with self._transaction() as db:
            self._overdue(db)
            action, inputs, deciders, expires_at, stored, state = self._read(db, record_id)
            if by not in json.loads(deciders):
                raise NotEntitled(f"{by!r} may not decide this")
            if state == "expired":
                raise ParkedExpired(f"record {record_id} has expired")
            if state != "waiting":
                raise NotWaiting(state)
            if digest != stored:
                raise StepChanged("the answer belongs to something else than this record")
            self._unchanged(action, inputs, deciders, expires_at, stored)
            now = self._clock()
            if now >= expires_at:
                expired = True
                db.execute("UPDATE parked SET state = 'expired' WHERE id = ?", (record_id,))
            else:
                db.execute(
                    "UPDATE parked SET state = ?, decided_by = ?, token = ?, run_until = ?"
                    " WHERE id = ?",
                    (
                        "running" if approve else "rejected",
                        by,
                        token,
                        now + self.run_limit,
                        record_id,
                    ),
                )
        if expired:
            raise ParkedExpired(f"record {record_id} has expired")
        if approve:
            self._continue(record_id, token, self._actions[action], json.loads(inputs))
        return self.status(record_id)

    def status(self, record_id: str) -> ParkedRecord:
        """How far the record is. Check who asks before you pass the result on."""
        with self._transaction() as db:
            self._overdue(db)
            row = db.execute(
                "SELECT state, result, error, decided_by, expires_at FROM parked WHERE id = ?",
                (record_id,),
            ).fetchone()
        if row is None:
            raise KeyError(record_id)
        state, result, error, decided_by, expires_at = row
        if state == "waiting" and self._clock() >= expires_at:
            state = "expired"
        loaded = None if result is None else json.loads(result)
        return ParkedRecord(record_id, state, loaded, error, decided_by)

    def sweep(self) -> int:
        """Mark expired and overdue records. Returns how many changed. Call it now and then."""
        with self._transaction() as db:
            changed = self._overdue(db)
            changed += db.execute(
                "UPDATE parked SET state = 'expired' WHERE state = 'waiting' AND expires_at <= ?",
                (self._clock(),),
            ).rowcount
        return changed

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()

    def _continue(self, record_id: str, token: str, action: Action, inputs: Any) -> None:
        state, result = "unknown", None
        error: str | None = "the step was interrupted"
        try:
            try:
                result = json.dumps(action.perform(inputs))
                state, error = "done", None
            except StepFailed as failure:
                state, error = "failed", str(failure)
            except Exception as failure:
                error = f"{type(failure).__name__}: {failure}"
        finally:
            with self._transaction() as db:
                db.execute(
                    "UPDATE parked SET state = ?, result = ?, error = ? WHERE id = ?"
                    " AND token = ? AND state IN ('running', 'unknown')",
                    (state, result, error, record_id, token),
                )

    def _overdue(self, db: sqlite3.Connection) -> int:
        return db.execute(
            "UPDATE parked SET state = 'unknown', error = 'no end was recorded'"
            " WHERE state = 'running' AND run_until <= ?",
            (self._clock(),),
        ).rowcount

    def _unchanged(
        self, action: str, inputs: str, deciders: str, expires_at: float, digest: str
    ) -> str:
        known = self._actions.get(action)
        if known is None:
            raise StepChanged(f"there is no action {action!r} any more")
        if _digest(action, known.definition, inputs, deciders, expires_at) != digest:
            raise StepChanged(f"{action!r} or its stored inputs changed after it was shown")
        return known.definition

    def _row(self, record_id: str) -> tuple[Any, ...]:
        with self._transaction() as db:
            return self._read(db, record_id)

    def _read(self, db: sqlite3.Connection, record_id: str) -> tuple[Any, ...]:
        row = db.execute(
            "SELECT action, inputs, deciders, expires_at, digest, state FROM parked WHERE id = ?",
            (record_id,),
        ).fetchone()
        if row is None:
            raise KeyError(record_id)
        return tuple(row)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.execute("COMMIT")
            except BaseException:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise
