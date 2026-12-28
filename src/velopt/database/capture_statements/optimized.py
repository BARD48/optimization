"""Run real code on a stand-in for its connection, and learn what it sends and how it is planned.

A query that was copied into a tool is a copy: the code goes on changing, the values were typed
by hand, and half of the statement was built by a condition nobody looked at. Here the code
itself runs. Its statements go to the real database, each one is explained with the values it
was given, and in the end everything is rolled back.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from itertools import chain, islice
from typing import Any

_COMMENTS = re.compile(r"(?:\s+|--[^\n]*(?:\n|$)|/\*.*?(?:\*/|$))*", re.DOTALL)
_OPENS = ("INSERT", "UPDATE", "DELETE", "REPLACE", "SAVEPOINT")


@dataclass(frozen=True)
class PlanStep:
    """One line of ``EXPLAIN QUERY PLAN``; ``depth`` is 0 for the outermost steps."""

    depth: int
    detail: str

    @property
    def is_full_scan(self) -> bool:
        """Whether the step reads a whole table, without even an index to read instead."""
        words = self.detail.split()
        return words[0] == "SCAN" and not {"INDEX", "CONSTANT"}.intersection(words)


@dataclass(frozen=True)
class Captured:
    """A statement as it was sent. Its values are kept, but neither printed nor shown by repr."""

    sql: str
    parameters: tuple[Any, ...] | dict[str, Any] = field(repr=False)
    plan: tuple[PlanStep, ...]

    def __str__(self) -> str:
        values = self.parameters
        if isinstance(values, dict):
            kinds = [f"{name}: {type(value).__name__}" for name, value in values.items()]
        else:
            kinds = [type(value).__name__ for value in values]
        lines = [f"{'  ' * (step.depth + 1)}{step.detail}" for step in self.plan]
        return "\n".join([f"{self.sql.strip()}  [{', '.join(kinds)}]", *lines])


def _first_words(sql: str) -> list[str]:
    start = _COMMENTS.match(sql)
    return sql[start.end() if start else 0 :].replace(";", " ").upper().split(None, 3)[:3]


class CapturingConnection:
    """Behaves like the ``sqlite3.Connection`` it is made from, inside one open transaction.

    ``commit`` and ``rollback`` work as the code expects, on savepoints, but nothing becomes
    permanent. Made by :func:`record_statements`, which also cleans up.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._real = connection
        self._changed = False
        #: What was sent, in order.
        self.statements: list[Captured] = []

    @property
    def in_transaction(self) -> bool:
        """As the code would see it on its own connection."""
        return self._changed

    def cursor(self) -> _CapturingCursor:
        return _CapturingCursor(self, self._real.cursor())

    def execute(self, sql: str, parameters: Any = (), /) -> _CapturingCursor:
        return self.cursor().execute(sql, parameters)

    def executemany(self, sql: str, rows: Iterable[Any], /) -> _CapturingCursor:
        return self.cursor().executemany(sql, rows)

    def executescript(self, script: str, /) -> _CapturingCursor:
        return self.cursor().executescript(script)

    def commit(self) -> None:
        self._real.execute("RELEASE velopt_step")
        self._real.execute("SAVEPOINT velopt_step")
        self._changed = False

    def rollback(self) -> None:
        self._real.execute("ROLLBACK TO velopt_step")
        self._changed = False

    def close(self) -> None:
        """Forget what was not committed, as closing does. The real connection stays open."""
        self.rollback()

    def __enter__(self) -> CapturingConnection:
        return self

    def __exit__(self, kind: object, *_: object) -> None:
        if kind is None:
            self.commit()
        else:
            self.rollback()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    def __setattr__(self, name: str, value: Any) -> None:
        own = name in ("_real", "_changed", "statements")
        object.__setattr__(self if own else self._real, name, value)

    def _before(self, sql: str, parameters: Any) -> bool:
        """Record and explain a statement. ``False`` when it was one about the transaction."""
        values = dict(parameters) if isinstance(parameters, Mapping) else tuple(parameters)
        words = _first_words(sql)
        first = words[0] if words else ""
        if first in ("BEGIN", "COMMIT", "END") or (first == "ROLLBACK" and "TO" not in words):
            self.statements.append(Captured(sql, values, ()))
            if first == "BEGIN":
                self._changed = True
            elif first == "ROLLBACK":
                self.rollback()
            else:
                self.commit()
            return False
        self.statements.append(Captured(sql, values, self._explain(sql, values)))
        self._changed = self._changed or first in _OPENS
        return True

    def _explain(self, sql: str, values: Any) -> tuple[PlanStep, ...]:
        cursor = self._real.cursor()
        cursor.row_factory = None
        try:
            rows = cursor.execute(f"EXPLAIN QUERY PLAN {sql}", values).fetchall()
        except sqlite3.Error:
            return ()  # not a statement with a plan, or a wrong one, which fails when it is run
        depths = {0: -1}
        steps = []
        for number, parent, _, detail in rows:
            depths[number] = depths.get(parent, -1) + 1
            steps.append(PlanStep(depths[number], detail))
        return tuple(steps)


class _CapturingCursor:
    def __init__(self, connection: CapturingConnection, real: sqlite3.Cursor) -> None:
        self.connection = connection
        self._real = real

    def __setattr__(self, name: str, value: Any) -> None:
        object.__setattr__(self if name in ("connection", "_real") else self._real, name, value)

    def execute(self, sql: str, parameters: Any = (), /) -> _CapturingCursor:
        if self.connection._before(sql, parameters):
            self._real.execute(sql, parameters)
        return self

    def executemany(self, sql: str, rows: Iterable[Any], /) -> _CapturingCursor:
        """Recorded once, with the values of the first row."""
        source = iter(rows)
        first = list(islice(source, 1))
        self.connection._before(sql, first[0] if first else ())
        self._real.executemany(sql, chain(first, source))
        return self

    def executescript(self, script: str, /) -> _CapturingCursor:
        """Statement by statement, because the real one would commit first."""
        statement = ""
        for part in re.split(r"(?<=;)", script):
            statement += part
            if sqlite3.complete_statement(statement):
                self.execute(statement)
                statement = ""
        if _first_words(statement):
            self.execute(statement)
        return self

    def __iter__(self) -> Iterator[Any]:
        return iter(self._real)

    def __next__(self) -> Any:
        return next(self._real)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)


def record_statements(
    connection: sqlite3.Connection, work: Callable[[CapturingConnection], object]
) -> list[Captured]:
    """Call ``work`` with a stand-in for ``connection``; return what it sent, with the plans.

    Nothing ``work`` writes is kept: its commits are only played, and at the end, or after an
    error, everything is rolled back. An error of ``work`` is raised. If a transaction is open
    already, it is left as it was before the call.

    While ``work`` runs, an authorizer on the connection refuses any other way to end the
    transaction; one that was set before is removed.
    """

    def guard(action: int, *_: object) -> int:
        return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_TRANSACTION else sqlite3.SQLITE_OK

    recorder = CapturingConnection(connection)
    nested = connection.in_transaction
    connection.execute("SAVEPOINT velopt_capture" if nested else "BEGIN")
    try:
        connection.execute("SAVEPOINT velopt_step")
        connection.set_authorizer(guard)
        work(recorder)
    finally:
        connection.set_authorizer(None)
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO velopt_capture" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE velopt_capture")
    return recorder.statements
