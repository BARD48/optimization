"""The usual way: go through the parents and ask each one for a child."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any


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
    """One index lookup for every parent, also for the many that have no child."""
    shown = ", ".join(f'p."{name}"' for name in (key, *columns))
    sql = f"""
        SELECT {shown} FROM "{parents}" AS p
        WHERE EXISTS (
            SELECT 1 FROM "{children}" AS c
            WHERE c."{foreign_key}" = p."{key}" AND ({child_where})
        )
        ORDER BY p."{key}"
    """
    return connection.execute(sql, parameters or {}).fetchall()
