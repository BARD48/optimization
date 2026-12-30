"""The usual way: the function stands in the select list and runs for every row."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any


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
    """The same pairs, with one call for each row, although most calls repeat an earlier one."""
    return connection.execute(
        f'SELECT "{key}", "{function}"("{group}") FROM "{table}" WHERE {where} ORDER BY "{key}"',
        parameters or {},
    ).fetchall()
