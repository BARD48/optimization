"""The usual way: the function alone decides, row by row."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any


def with_implied(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    *,
    exact: str,
    implied: str,
    order_by: str,
    parameters: Mapping[str, Any] | None = None,
) -> list[Any]:
    """The same rows without using ``implied``: the exact condition is tried on every row."""
    del implied
    shown = ", ".join(f'"{name}"' for name in columns)
    return connection.execute(
        f'SELECT {shown} FROM "{table}" WHERE {exact} ORDER BY "{order_by}"', parameters or {}
    ).fetchall()
