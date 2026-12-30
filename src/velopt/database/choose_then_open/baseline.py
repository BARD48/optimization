"""The usual way: join, filter, sort, and keep the first rows, all in one step."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any


def newest_with_details(
    connection: sqlite3.Connection,
    items: str,
    details: str,
    *,
    key: str,
    item_key: str,
    order_by: str,
    columns: Sequence[str],
    detail_columns: Sequence[str],
    limit: int,
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
    required: bool = False,
) -> list[Any]:
    """Every row that passes the filter is joined and sorted, also those that are cut off."""
    shown = [f'i."{c}"' for c in columns] + [f'd."{c}"' for c in detail_columns]
    sql = f"""
        SELECT {", ".join(shown)}
        FROM (SELECT * FROM "{items}" WHERE {where}) AS i
        {"JOIN" if required else "LEFT JOIN"} "{details}" AS d ON d."{item_key}" = i."{key}"
        ORDER BY i."{order_by}" DESC, i."{key}" DESC
        LIMIT :velopt_limit
    """
    return connection.execute(sql, {**(parameters or {}), "velopt_limit": limit}).fetchall()
