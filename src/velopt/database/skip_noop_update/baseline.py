"""The usual way: set the values, whatever is stored."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from typing import Any


def update_changed(
    connection: sqlite3.Connection,
    table: str,
    key: str,
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
) -> int:
    """Every row that exists is written and counted, also when nothing about it changes."""
    changes = ", ".join(f'"{column}" = ?' for column in columns)
    outside = not connection.in_transaction
    changed = connection.executemany(
        f'UPDATE "{table}" SET {changes} WHERE "{key}" = ?',
        ((*new, key_value) for key_value, *new in rows),
    ).rowcount
    if outside:
        connection.commit()
    return max(changed, 0)
