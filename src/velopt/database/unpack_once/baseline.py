"""The usual way: every expression reads the column."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import psycopg


def unpacked_rows(
    connection: psycopg.Connection[Any],
    table: str,
    select: str,
    *,
    copies: Mapping[str, str],
    where: str = "true",
    then: str = "true",
    tail: str = "",
    params: Sequence[Any] | Mapping[str, Any] | None = None,
) -> list[Any]:
    """The same query without copies.

    ``unpacked.<column>`` is the column itself here: the planner merges the subquery back, so each
    expression fetches and unpacks the stored value on its own.
    """
    if not (table.isidentifier() and copies and all(name.isidentifier() for name in copies)):
        raise ValueError("plain table and column names are needed")
    names = ", ".join(f'"{table}"."{name}" AS "{name}"' for name in copies)
    query = (
        f'SELECT {select} FROM "{table}" CROSS JOIN LATERAL (SELECT {names}) AS unpacked '
        f"WHERE ({where}) AND ({then}) {tail}"
    )
    return connection.execute(query, params).fetchall()
