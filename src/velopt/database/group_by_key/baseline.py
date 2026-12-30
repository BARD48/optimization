"""The usual way: join, and group by everything that is shown."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import psycopg


def aggregated_rows(
    connection: psycopg.Connection[Any],
    parent: str,
    child: str,
    *,
    key: str,
    child_key: str,
    columns: Sequence[str],
    aggregates: Mapping[str, tuple[str, str]],
    where: str = "true",
    params: Mapping[str, Any] | None = None,
) -> list[Any]:
    """Every wide column is carried through the join and is part of the grouping key."""
    names = [parent, child, key, child_key, *columns, *aggregates]
    if not (columns and aggregates and all(name.isidentifier() for name in names)):
        raise ValueError("plain names, at least one column and one aggregate")
    grouped = ", ".join(f'p."{name}"' for name in dict.fromkeys((key, *columns)))
    shown = [f'p."{name}"' for name in columns]
    shown += [f'coalesce({sql}, {empty}) AS "{name}"' for name, (sql, empty) in aggregates.items()]
    query = (
        f'SELECT {", ".join(shown)} FROM "{parent}" AS p '
        f'LEFT JOIN "{child}" AS c ON c."{child_key}" = p."{key}" '
        f'WHERE {where} GROUP BY {grouped} ORDER BY p."{key}"'
    )
    return connection.execute(query, params).fetchall()
