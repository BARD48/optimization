"""The usual way: one DELETE for everything."""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any


def delete_in_batches(
    connection: sqlite3.Connection,
    table: str,
    where: str,
    parameters: Mapping[str, Any] | None = None,
) -> int:
    """All rows in one transaction: nobody else can write until the last one is deleted."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        deleted = connection.execute(
            f'DELETE FROM "{table}" WHERE {where}', parameters or {}
        ).rowcount
        connection.execute("COMMIT")
    except BaseException:
        connection.rollback()
        raise
    return deleted
