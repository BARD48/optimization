"""A function of the parent, called once for each parent.

``SELECT id, may_read(folder) FROM documents`` calls the function for every document, although its
answer depends on the folder alone. Distinct folders first, one call for each, then the answers are
joined back to the documents.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any

# Without this word SQLite may merge the inner query into the outer one and call the function per
# row again. Versions before 3.35 do not know it, and keep a query with DISTINCT apart by itself.
_APART = "AS MATERIALIZED" if sqlite3.sqlite_version_info >= (3, 35) else "AS"


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table, column or function name: {name!r}")
    return f'"{name}"'


def per_group_function(
    connection: sqlite3.Connection,
    table: str,
    *,
    key: str,
    group: str,
    function: str,
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
) -> list[Any]:
    """``(key, function(group))`` for the rows of ``table`` that meet ``where``, sorted by ``key``.

    ``function`` is the name of an SQL function with one argument, registered on the connection or
    built in. It is called once for each distinct value of ``group`` among the selected rows, NULL
    included, so its answer must depend on that value alone and not change during the query.

    ``where`` is SQL written in the program, never text from a user; values go in as ``:name``
    through ``parameters``. Raises ``ValueError`` for a name that is not a plain identifier. An
    error inside the function surfaces as ``sqlite3.OperationalError``.
    """
    source, key_, group_ = _quoted(table), _quoted(key), _quoted(group)
    # IS compares NULL as a value, so rows without a parent find their answer as well.
    sql = f"""
        WITH chosen AS (
            SELECT {source}.{key_} AS item, {source}.{group_} AS owner FROM {source} WHERE {where}
        ), answers {_APART} (
            SELECT owner, {_quoted(function)}(owner) AS answer
            FROM (SELECT DISTINCT owner FROM chosen)
        )
        SELECT chosen.item, answers.answer
        FROM chosen LEFT JOIN answers ON answers.owner IS chosen.owner
        ORDER BY chosen.item
    """
    return connection.execute(sql, parameters or {}).fetchall()
