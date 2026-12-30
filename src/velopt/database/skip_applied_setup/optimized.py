"""Setup statements that run once, and again only when something is missing.

``CREATE TABLE IF NOT EXISTS`` can be repeated at every start without harm, but not for free:
each start asks for the write lock, waits for whoever has it, and runs every statement to find
out that there is nothing to do. Here a start first reads: a stored digest says which statements
were applied last, and the catalog says whether what they made is still there, unchanged. Only
if one of the two disagrees is the lock taken and the setup run.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass

_RECORD = """
CREATE TABLE IF NOT EXISTS applied_setup (
    name TEXT PRIMARY KEY NOT NULL,
    digest TEXT NOT NULL,
    objects TEXT NOT NULL
)"""


class SchemaDrift(RuntimeError):
    """Objects exist, but not as the setup defines them. ``objects`` names them."""

    def __init__(self, objects: Sequence[str]) -> None:
        super().__init__(f"not as the setup defines it: {', '.join(objects)}")
        self.objects = list(objects)


@dataclass(frozen=True)
class Always:
    """A statement that has to run at every start, for example a setting of the connection."""

    sql: str


@dataclass(frozen=True)
class Applied:
    """What a start did: ``reason`` is ``unchanged``, ``first``, ``changed`` or ``missing``."""

    reason: str
    statements: int


def _objects(connection: sqlite3.Connection) -> dict[str, str]:
    """``"table item"`` to its definition, as the catalog holds it."""
    rows = connection.execute(
        "SELECT type, name, sql FROM main.sqlite_master WHERE sql IS NOT NULL"
    ).fetchall()
    return {f"{kind} {name}": sql for kind, name, sql in rows}


def _what_is_wrong(connection: sqlite3.Connection, name: str, digest: str) -> str | None:
    """Why the setup has to run, or ``None``. Reads only."""
    there = _objects(connection)
    if "table applied_setup" not in there:
        return "first"
    row = connection.execute(
        "SELECT digest, objects FROM applied_setup WHERE name = ?", (name,)
    ).fetchone()
    if row is None:
        return "first"
    if row[0] != digest:
        return "changed"
    wanted = json.loads(row[1])
    return None if all(there.get(key) == sql for key, sql in wanted.items()) else "missing"


def _wanted(statements: Sequence[str]) -> dict[str, str]:
    """What the statements make in an empty database."""
    scratch = sqlite3.connect(":memory:")
    try:
        for statement in statements:
            scratch.execute(statement)
        return _objects(scratch)
    finally:
        scratch.close()


def _different(there: dict[str, str], wanted: dict[str, str]) -> list[str]:
    """The wanted objects that exist, but in another version. White space does not count."""
    return [
        key for key, sql in wanted.items() if key in there and there[key].split() != sql.split()
    ]


def ensure_schema(
    connection: sqlite3.Connection, statements: Sequence[str | Always], *, name: str = "main"
) -> Applied:
    """Make sure that ``statements`` are applied, and run them only if they are not.

    Each of them is one statement that may be repeated without harm (``IF NOT EXISTS``, ``INSERT
    OR IGNORE``), and together they must work on an empty database. They run in one transaction,
    all or none, when they were never applied, when their text changed, or when a table, index,
    view or trigger they make is missing or different. If it still is different afterwards,
    because ``IF NOT EXISTS`` passes over it, :class:`SchemaDrift` is raised and nothing is
    changed. Several programs may start at once: one applies, the others find it done.

    Statements wrapped in :class:`Always` run at every call, after the others and outside their
    transaction. ``name`` tells apart several setups in one database.

    An open transaction raises ``sqlite3.ProgrammingError``. A lock that is not free within the
    connection's timeout, or a wrong statement, raises ``sqlite3.OperationalError``.
    """
    if connection.in_transaction:
        raise sqlite3.ProgrammingError("ensure_schema needs a transaction of its own")
    once = [one for one in statements if not isinstance(one, Always)]
    always = [one.sql for one in statements if isinstance(one, Always)]
    digest = hashlib.sha256(json.dumps(once).encode()).hexdigest()
    ran = 0
    reason = _what_is_wrong(connection, name, digest)
    if reason is not None:
        wanted = _wanted(once)
        connection.execute("BEGIN IMMEDIATE")
        try:
            reason = _what_is_wrong(connection, name, digest)  # another start may have done it
            if reason is not None:
                try:
                    for statement in once:
                        connection.execute(statement)
                        ran += 1
                except sqlite3.OperationalError as error:
                    # An old version of a table is often what the statement stumbled over.
                    if wrong := _different(_objects(connection), wanted):
                        raise SchemaDrift(wrong) from error
                    raise
                there = _objects(connection)
                wrong = _different(there, wanted) + [key for key in wanted if key not in there]
                if wrong:
                    raise SchemaDrift(wrong)
                connection.execute(_RECORD)
                connection.execute(
                    "INSERT OR REPLACE INTO applied_setup VALUES (?, ?, ?)",
                    (name, digest, json.dumps({key: there[key] for key in wanted})),
                )
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
    for statement in always:
        with connection:
            connection.execute(statement)
        ran += 1
    return Applied(reason or "unchanged", ran)
