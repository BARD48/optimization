"""The usual way: every question gets its own connection and its own moment."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from contextlib import closing
from typing import Any

from velopt.database.single_snapshot_reads.optimized import Query


def read_apart(
    connect: Callable[[], sqlite3.Connection], queries: Mapping[str, Query]
) -> dict[str, list[Any]]:
    """The same rows as long as nobody writes in between. ``connect`` opens or lends one."""
    results: dict[str, list[Any]] = {}
    for name, query in queries.items():
        sql, parameters = (query, ()) if isinstance(query, str) else query
        with closing(connect()) as connection:
            results[name] = connection.execute(sql, parameters).fetchall()
    return results
