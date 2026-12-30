"""Parents that have at least one child, found by asking just that.

A join returns a parent once per child, and ``DISTINCT`` then compares whole rows to undo it. An
``EXISTS`` test stops at the first child it meets and never makes a repeat.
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


def parents_with_child(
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
    """Rows ``(key, *columns)`` of ``parents`` that have a child, sorted by ``key``, each once.

    ``foreign_key`` is the column of ``children`` that refers to ``key``. ``child_where`` narrows
    which children count, for example ``"state = :state"`` with ``parameters={"state": "open"}``;
    it is SQL written in the program, never text from a user, and sees the columns of ``children``.

    An index on ``foreign_key`` (and the columns of ``child_where``) makes each test one lookup.
    Raises ``ValueError`` for a name that is not a plain identifier.
    """
    parents_, children_, key_ = _quoted(parents), _quoted(children), _quoted(key)
    shown = ", ".join(f"p.{name}" for name in (key_, *map(_quoted, columns)))
    sql = f"""
        SELECT {shown} FROM {parents_} AS p
        WHERE EXISTS (
            SELECT 1 FROM {children_} AS c
            WHERE c.{_quoted(foreign_key)} = p.{key_} AND ({child_where})
        )
        ORDER BY p.{key_}
    """
    return connection.execute(sql, parameters or {}).fetchall()
