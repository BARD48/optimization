"""The usual way: join each row with the elements of its array and group by the row again."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any


def sum_by_grouping(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    array: str,
    *,
    fold: str = "sum",
    where: str = "1",
    parameters: Sequence[Any] | Mapping[str, Any] = (),
) -> list[tuple[Any, ...]]:
    """``columns`` must hold a unique one, or rows that look alike become one."""
    wanted = ", ".join(f'"{table}"."{column}"' for column in columns)
    return connection.execute(
        f'SELECT {wanted}, {fold}(element.value) FROM "{table}"'
        f' LEFT JOIN json_each("{table}"."{array}") AS element'
        f" WHERE {where} GROUP BY {wanted}",
        parameters,
    ).fetchall()
