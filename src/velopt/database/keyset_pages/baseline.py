"""The usual way: LIMIT and OFFSET."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from typing import Any


def fetch_page(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    *,
    order_by: str,
    key: str,
    size: int,
    number: int = 0,
    descending: bool = False,
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
) -> list[tuple[Any, ...]]:
    """Page ``number``, from 0. The database walks over all rows of the pages before it."""
    shown = ", ".join(f'"{name}"' for name in columns)
    way = "DESC" if descending else "ASC"
    return connection.execute(
        f'SELECT {shown} FROM "{table}" WHERE {where} '
        f'ORDER BY "{order_by}" {way}, "{key}" {way} LIMIT :size OFFSET :offset',
        {**(parameters or {}), "size": size, "offset": number * size},
    ).fetchall()


def iter_keyset(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    *,
    order_by: str,
    key: str,
    size: int = 500,
    descending: bool = False,
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
) -> Iterator[tuple[Any, ...]]:
    """The same rows as the optimized walk, as long as nothing is written in the meantime."""
    number = 0
    while True:
        rows = fetch_page(
            connection,
            table,
            columns,
            order_by=order_by,
            key=key,
            size=size,
            number=number,
            descending=descending,
            where=where,
            parameters=parameters,
        )
        yield from rows
        if len(rows) < size:
            return
        number += 1
