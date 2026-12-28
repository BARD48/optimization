"""The usual way: search the table and let row-level security do the rest."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import psycopg
from psycopg import sql


def policy_search(
    connection: psycopg.Connection[Any],
    table: str,
    columns: Sequence[str],
    match_column: str,
    wanted: str,
) -> list[tuple[Any, ...]]:
    """The policy must come before any operator that could leak a row, so no index is used."""
    query = sql.SQL("SELECT {} FROM {} WHERE {} @@ %s::tsquery").format(
        sql.SQL(", ").join(map(sql.Identifier, columns)),
        sql.Identifier(*table.split(".")),
        sql.Identifier(match_column),
    )
    return connection.execute(query, (wanted,)).fetchall()
