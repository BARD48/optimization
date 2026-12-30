"""The usual way: one UPDATE for each row, all in one transaction."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from typing import Any

from velopt.database.bulk_update.optimized import Updated


def update_each(
    connection: sqlite3.Connection,
    table: str,
    key: str,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
) -> Updated:
    """With a server in between, every one of these waits for its own answer."""
    changes = ", ".join(f'"{column}" = ?' for column in columns)
    sql = f'UPDATE "{table}" SET {changes} WHERE "{key}" = ?'
    count = statements = 0
    missing = []
    with connection:
        for key_value, *new in rows:
            changed = connection.execute(sql, (*new, key_value)).rowcount
            statements += 1
            count += changed
            if not changed:
                missing.append(key_value)
    return Updated(count, missing, statements)
