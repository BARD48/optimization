"""Publish an item as soon as it is useful, and let slow enrichments follow one by one.

What an item cannot do without is stored in one transaction, together with the list of what is
still to come. From then on readers find it, and see what it lacks. Each enrichment is a small job
of its own: it can fail, be repeated or be interrupted without taking the item back. Its result is
accepted only for the version it was made from.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from types import TracebackType
from typing import Any

_SCHEMA = (
    # AUTOINCREMENT never gives a number twice, so a version also survives a removal of its item.
    "CREATE TABLE IF NOT EXISTS staged_items (version INTEGER PRIMARY KEY AUTOINCREMENT,"
    " key TEXT NOT NULL UNIQUE, value TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS staged_extras (version INTEGER NOT NULL, place INTEGER NOT NULL,"
    " name TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'waiting', attempts INTEGER NOT NULL"
    " DEFAULT 0, result TEXT, error TEXT, PRIMARY KEY (version, name))",
    "CREATE INDEX IF NOT EXISTS staged_waiting ON staged_extras (version, place)"
    " WHERE state = 'waiting'",
)


@dataclass(frozen=True)
class StagedItem:
    """An item as it stands now. ``value`` is complete from the first moment.

    ``extras`` holds the results of the enrichments that are done, by name. ``waiting`` names those
    that may still come, ``failed`` those that were given up, with the last error.
    """

    key: str
    version: int
    value: Any
    extras: dict[str, Any]
    waiting: tuple[str, ...]
    failed: dict[str, str]

    @property
    def complete(self) -> bool:
        return not self.waiting and not self.failed


Enrichment = Callable[[StagedItem], Any]


@dataclass(frozen=True)
class StageReport:
    """What one call of :func:`run_stages` did. ``stale`` results came too late and were dropped."""

    added: int = 0
    failed: int = 0
    stale: int = 0


class StagedItems:
    """Items and their outstanding enrichments, in one SQLite file or in memory (the default).

    Values and results are JSON. An enrichment is begun at most ``max_attempts`` times for one
    version; an attempt that died with its process counts too.

    Threads can share one object. Several processes can use one file.
    """

    def __init__(self, path: str | os.PathLike[str] = ":memory:", *, max_attempts: int = 3) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self.max_attempts = max_attempts
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        try:
            with self._transaction() as db:
                for statement in _SCHEMA:
                    db.execute(statement)
        except BaseException:
            self._db.close()
            raise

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

    def publish(self, key: str, value: Any, enrichments: Sequence[str] = ()) -> StagedItem:
        """Make ``value`` visible under ``key`` and note which enrichments are to follow.

        Replaces an earlier version together with its extras; what is still being computed for that
        version will be refused.
        """
        if len(set(enrichments)) != len(enrichments):
            raise ValueError("the names of the enrichments must differ")
        body = json.dumps(value)
        with self._transaction() as db:
            self._delete(db, key)
            version = db.execute(
                "INSERT INTO staged_items (key, value) VALUES (?, ?)", (key, body)
            ).lastrowid
            assert version is not None
            db.executemany(
                "INSERT INTO staged_extras (version, place, name) VALUES (?, ?, ?)",
                [(version, place, name) for place, name in enumerate(enrichments)],
            )
        return StagedItem(key, version, json.loads(body), {}, tuple(enrichments), {})

    def get(self, key: str) -> StagedItem | None:
        """The item with everything that is ready by now, or ``None`` if there is no such key."""
        with self._transaction() as db:
            return self._read(db, key)

    def remove(self, key: str) -> bool:
        """Delete the item and its extras; returns whether it existed."""
        with self._transaction() as db:
            return self._delete(db, key)

    def attach(self, item: StagedItem, name: str, result: Any) -> bool:
        """Add the result of an enrichment that was made from ``item``.

        ``False`` means that nothing was changed: the item has another version by now, is gone, or
        this result is already there.
        """
        body = json.dumps(result)
        with self._transaction() as db:
            changed = db.execute(
                "UPDATE staged_extras SET state = 'done', result = ?, error = NULL"
                " WHERE version = ? AND name = ? AND state <> 'done'",
                (body, item.version, name),
            )
            return changed.rowcount == 1

    def _begin(
        self, names: Sequence[str], after: tuple[int, int]
    ) -> tuple[StagedItem, str, int] | None:
        """Count an attempt of the first waiting enrichment behind ``after`` and return it."""
        with self._transaction() as db:
            db.execute(  # the last attempt of these died together with its process
                "UPDATE staged_extras SET state = 'failed', error = 'interrupted'"
                " WHERE state = 'waiting' AND attempts >= ?",
                (self.max_attempts,),
            )
            row = db.execute(
                "SELECT i.key, e.name, e.place FROM staged_extras e JOIN staged_items i USING"
                " (version) WHERE e.state = 'waiting' AND (e.version, e.place) > (?, ?)"
                f" AND e.name IN ({', '.join('?' * len(names))})"
                " ORDER BY e.version, e.place LIMIT 1",
                (*after, *names),
            ).fetchone()
            if row is None:
                return None
            key, name, place = row
            item = self._read(db, key)
            assert item is not None
            db.execute(
                "UPDATE staged_extras SET attempts = attempts + 1 WHERE version = ? AND name = ?",
                (item.version, name),
            )
        return item, name, place

    def _fail(self, item: StagedItem, name: str, error: Exception) -> None:
        with self._transaction() as db:
            db.execute(
                "UPDATE staged_extras SET error = ?,"
                " state = CASE WHEN attempts >= ? THEN 'failed' ELSE state END"
                " WHERE version = ? AND name = ? AND state = 'waiting'",
                (f"{type(error).__name__}: {error}", self.max_attempts, item.version, name),
            )

    @staticmethod
    def _delete(db: sqlite3.Connection, key: str) -> bool:
        db.execute(
            "DELETE FROM staged_extras WHERE version ="
            " (SELECT version FROM staged_items WHERE key = ?)",
            (key,),
        )
        return db.execute("DELETE FROM staged_items WHERE key = ?", (key,)).rowcount == 1

    @staticmethod
    def _read(db: sqlite3.Connection, key: str) -> StagedItem | None:
        row = db.execute("SELECT version, value FROM staged_items WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        extras, waiting, failed = {}, [], {}
        for name, state, result, error in db.execute(
            "SELECT name, state, result, error FROM staged_extras WHERE version = ? ORDER BY place",
            (row[0],),
        ):
            if state == "done":
                extras[name] = json.loads(result)
            elif state == "failed":
                failed[name] = error
            else:
                waiting.append(name)
        return StagedItem(key, row[0], json.loads(row[1]), extras, tuple(waiting), failed)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def __enter__(self) -> StagedItems:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()


def run_stages(
    items: StagedItems, enrichments: Mapping[str, Enrichment], *, limit: int | None = None
) -> StageReport:
    """Work off waiting enrichments, oldest item first, and return when none is left to try.

    An enrichment is a function that gets the item, with the extras that are already there, and
    returns its result as JSON. One that raises an ``Exception`` is noted at the item and tried
    again by the next call, until it has used up its attempts; the others go on. Names without a
    function here stay waiting, so different workers can look after different enrichments.
    ``limit`` ends the call after that many attempts.

    A process that dies in here loses only the enrichment it was working on. Two workers that run
    at the same time may both compute the same result; it is stored once.
    """
    added = failed = stale = 0
    behind = (0, -1)  # each waiting enrichment gets one attempt in a call, so the call ends
    names = list(enrichments)
    while limit is None or added + failed + stale < limit:
        begun = items._begin(names, behind)
        if begun is None:
            break
        item, name, place = begun
        behind = (item.version, place)
        try:
            fresh = items.attach(item, name, enrichments[name](item))
        except Exception as error:
            items._fail(item, name, error)
            failed += 1
        else:
            added += fresh
            stale += not fresh
    return StageReport(added, failed, stale)
