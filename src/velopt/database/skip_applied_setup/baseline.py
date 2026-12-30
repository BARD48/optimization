"""The usual way: run all setup statements at every start and rely on IF NOT EXISTS."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence

from velopt.database.skip_applied_setup.optimized import Always, Applied


def apply_all(connection: sqlite3.Connection, statements: Sequence[str | Always]) -> Applied:
    """Right on an empty database. On any other it takes the write lock to change nothing."""
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        for statement in statements:
            if not isinstance(statement, Always):
                connection.execute(statement)
    for statement in statements:
        if isinstance(statement, Always):
            with connection:
                connection.execute(statement.sql)
    return Applied("repeated", len(statements))
