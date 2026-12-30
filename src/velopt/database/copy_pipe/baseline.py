"""The usual way: select the rows from one server and insert them into the other."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import psycopg
from psycopg import sql


def select_and_insert(
    source: psycopg.Connection[Any],
    target: psycopg.Connection[Any],
    table: str,
    columns: Sequence[str],
    *,
    batch: int = 1000,
) -> int:
    """Batches from a server-side cursor, so memory is bounded; every value becomes an object."""
    name = sql.Identifier(*table.split("."))
    names = sql.SQL(", ").join(map(sql.Identifier, columns))
    read = sql.SQL("SELECT {} FROM {}").format(names, name)
    write = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        name, names, sql.SQL(", ").join(sql.Placeholder() * len(columns))
    )
    count = 0
    with (
        source.transaction(),
        target.transaction(),
        source.cursor(name="velopt_rows") as reader,
        target.cursor() as writer,
    ):
        reader.execute(read)
        while rows := reader.fetchmany(batch):
            writer.executemany(write, rows)
            count += len(rows)
    return count
