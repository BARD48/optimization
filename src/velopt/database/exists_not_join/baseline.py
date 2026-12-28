"""The usual way: join the children, then remove the repeated parents."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any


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
    """One row per child is made and compared, although one child would settle the question."""
    shown = ", ".join(f'p."{name}"' for name in (key, *columns))
    sql = f"""
        SELECT DISTINCT {shown} FROM "{parents}" AS p
        JOIN (SELECT "{foreign_key}" AS parent FROM "{children}" WHERE {child_where}) AS c
        ON c.parent = p."{key}"
        ORDER BY p."{key}"
    """
    return connection.execute(sql, parameters or {}).fetchall()
