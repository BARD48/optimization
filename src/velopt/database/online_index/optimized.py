"""Create or replace an index while the table is in use.

``CREATE INDEX`` keeps all writers out until it is done. ``CREATE INDEX CONCURRENTLY`` does not,
but leaves work to the caller: it cannot run in a transaction, two processes that start together
get in each other's way, and a build that fails leaves an invalid index, which costs time on
every write, serves no query, and satisfies ``IF NOT EXISTS``. That clause also accepts an index
of the same name with another definition. This module looks into the catalog first and then does
what is missing.
"""

from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from typing import Any, Literal, LiteralString

import psycopg
from psycopg import sql
from psycopg.pq import TransactionStatus

Outcome = Literal["present", "built", "rebuilt", "replaced", "busy"]

_NEW, _OLD = "__new", "__old"
_LONGEST_NAME = 63 - len(_NEW)

_INDEXES = """
SELECT c.relname, i.indisvalid AND i.indisready, i.indrelid = %(table)s::regclass,
       EXISTS (SELECT 1 FROM pg_constraint WHERE conindid = c.oid),
       i.indisunique, split_part(pg_get_indexdef(c.oid), ' USING ', 1),
       pg_get_indexdef(c.oid)
FROM pg_class c JOIN pg_index i ON i.indexrelid = c.oid
WHERE c.relname = ANY(%(names)s)
  AND c.relnamespace = (SELECT relnamespace FROM pg_class WHERE oid = %(table)s::regclass)"""
_LOCK = "hashtextextended('build index ' || %s::regclass::oid || ' ' || %s, 0)"


@dataclass(frozen=True)
class _Index:
    valid: bool
    on_this_table: bool
    of_a_constraint: bool
    #: Unique or not, and everything after ``USING`` in the server's own words.
    meaning: tuple[bool, str]


def ensure_index(
    connection: psycopg.Connection[Any],
    table: str,
    name: str,
    definition: LiteralString,
    *,
    unique: bool = False,
) -> Outcome:
    """Bring the index ``name`` of ``table`` to ``definition`` without stopping writers.

    ``definition`` is what follows the table in ``CREATE INDEX``: ``"(lower(title))"`` or
    ``"USING gin (tags) WHERE public"``. It is SQL and must come from the program. Returns

    - ``"present"``: there was nothing to do (the usual answer, after a look into the catalog);
    - ``"built"``: there was none; ``"rebuilt"``: there was an invalid one;
    - ``"replaced"``: it had another definition. The new one was built beside it, the two were
      swapped by renaming, and the old one was dropped, so queries always had an index;
    - ``"busy"``: another process is building it now. This call has not waited for it.

    A failed build is cleaned up before its error is raised; after a crash, the next call does
    it. Raises ``ValueError`` when the connection is not in autocommit mode or is in a
    transaction, when there is no such table, when the name is too long or belongs to another
    table's index, and when an index that would have to change belongs to a constraint.
    """
    if not connection.autocommit or connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("an online build needs autocommit mode and no open transaction")
    if not 0 < len(name.encode()) <= _LONGEST_NAME:
        raise ValueError(f"the name of the index must have 1 to {_LONGEST_NAME} bytes")
    builder = _Builder(connection, table, name, definition, unique)
    if builder.is_present():
        return "present"
    parameters = (builder.table_text, name)
    granted = connection.execute(f"SELECT pg_try_advisory_lock({_LOCK})", parameters).fetchone()
    if not (granted and granted[0]):
        return "busy"
    try:
        return builder.build()
    finally:
        with suppress(psycopg.OperationalError):  # a lost connection has no locks any more
            connection.execute(f"SELECT pg_advisory_unlock({_LOCK})", parameters)


class _Builder:
    def __init__(
        self,
        connection: psycopg.Connection[Any],
        table: str,
        name: str,
        definition: LiteralString,
        unique: bool,
    ) -> None:
        self.connection, self.name = connection, name
        self.definition, self.unique = sql.SQL(definition), unique
        self.table_text = sql.Identifier(*table.split(".")).as_string(connection)
        row = connection.execute(
            "SELECT nspname, relname FROM pg_class JOIN pg_namespace n ON n.oid = relnamespace"
            " WHERE pg_class.oid = to_regclass(%s)",
            (self.table_text,),
        ).fetchone()
        if row is None:
            raise ValueError(f"there is no table {table}")
        self.schema, self.table = row[0], sql.Identifier(*row)

    def is_present(self) -> bool:
        found = self._find()
        index = found.get(self.name)
        return (
            index is not None
            and index.valid
            and len(found) == 1  # nothing was left behind by a crash
            and index.meaning == self._wanted()
        )

    def build(self) -> Outcome:
        found = self._find()
        for leftover in (self.name + _NEW, self.name + _OLD):
            if leftover in found:
                self._drop(leftover)
        index = found.get(self.name)
        if index is None:
            self._create(self.name)
            return "built"
        if index.valid and index.meaning == self._wanted():
            return "present"
        if index.of_a_constraint:
            raise ValueError(f"{self.name} belongs to a constraint; change that instead")
        if not index.valid:
            self._drop(self.name)
            self._create(self.name)
            return "rebuilt"
        self._create(self.name + _NEW)
        with self.connection.transaction():
            self._rename(self.name, self.name + _OLD)
            self._rename(self.name + _NEW, self.name)
        self._drop(self.name + _OLD)
        return "replaced"

    def _find(self) -> dict[str, _Index]:
        rows = self.connection.execute(
            _INDEXES,
            {"table": self.table_text, "names": [self.name, self.name + _NEW, self.name + _OLD]},
        )
        found = {
            name: _Index(valid, here, constraint, (unique, text[len(before) :]))
            for name, valid, here, constraint, unique, before, text in rows
        }
        for name, index in found.items():
            if not index.on_this_table:
                raise ValueError(f"{name} is an index of another table")
        return found

    def _wanted(self) -> tuple[bool, str]:
        """The definition as the server writes it, from an empty copy of the table.

        Comparing with the text of the caller would find a difference in every space.
        """
        probe = sql.Identifier("ensure_index_probe")
        with self.connection.transaction(force_rollback=True):
            self.connection.execute(
                sql.SQL("CREATE TEMP TABLE {} (LIKE {})").format(probe, self.table)
            )
            self.connection.execute(
                sql.SQL("CREATE INDEX ON pg_temp.{} {}").format(probe, self.definition)
            )
            row = self.connection.execute(
                "SELECT pg_get_indexdef(indexrelid) FROM pg_index"
                " WHERE indrelid = 'pg_temp.ensure_index_probe'::regclass"
            ).fetchone()
        text = str(row[0]) if row else ""
        return self.unique, text[text.index(" USING ") :]

    def _create(self, name: str) -> None:
        query = sql.SQL("CREATE {} INDEX CONCURRENTLY {} ON {} {}").format(
            sql.SQL("UNIQUE" if self.unique else ""),
            sql.Identifier(name),
            self.table,
            self.definition,
        )
        try:
            self.connection.execute(query)
        except psycopg.Error:
            with suppress(psycopg.Error):  # the first error is the one that matters
                self._drop(name)
            raise

    def _drop(self, name: str) -> None:
        self.connection.execute(
            sql.SQL("DROP INDEX CONCURRENTLY IF EXISTS {}").format(
                sql.Identifier(self.schema, name)
            )
        )

    def _rename(self, name: str, new_name: str) -> None:
        self.connection.execute(
            sql.SQL("ALTER INDEX {} RENAME TO {}").format(
                sql.Identifier(self.schema, name), sql.Identifier(new_name)
            )
        )
