"""Parents of a small set of children: read the children first, then look up their parents.

Asking each of a million parents "do you have a complaint?" is a million questions, when the whole
complaints table has fifty rows. Those fifty rows already name the parents.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def parents_of_rare_children(
    connection: sqlite3.Connection,
    parents: str,
    children: str,
    *,
    key: str,
    foreign_key: str,
    columns: Sequence[str] = (),
    child_where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
) -> list[Any]:
    """Rows ``(key, *columns)`` of the parents that have a child, sorted by ``key``, each once.

    ``foreign_key`` is the column of ``children`` that refers to ``key``, the unique key of
    ``parents``. ``child_where`` narrows which children count; it is SQL written in the program,
    never text from a user, and values go in as ``:name`` through ``parameters``.

    The cost follows the number of children and not that of the parents. Raises ``ValueError`` for
    a name that is not a plain identifier.
    """
    parents_, children_, key_ = _quoted(parents), _quoted(children), _quoted(key)
    shown = ", ".join(f"p.{name}" for name in (key_, *map(_quoted, columns)))
    # CROSS JOIN tells SQLite to keep this order: the few keys outside, the lookups inside.
    sql = f"""
        SELECT {shown}
        FROM (
            SELECT DISTINCT {children_}.{_quoted(foreign_key)} AS parent
            FROM {children_} WHERE {child_where}
        ) AS few
        CROSS JOIN {parents_} AS p ON p.{key_} = few.parent
        ORDER BY p.{key_}
    """
    return connection.execute(sql, parameters or {}).fetchall()
