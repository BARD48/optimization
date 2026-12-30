"""The usual way: one row, one statement, one round trip, and the next."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import psycopg

from velopt.database.pipelined_writes.optimized import Step, WriteFailed


def write_rows(connection: psycopg.Connection[Any], steps: Iterable[Step]) -> dict[str, int]:
    """Every statement waits until the server has answered the one before."""
    written: dict[str, int] = {}
    with connection.transaction():
        for step in steps:
            written[step.name] = 0
            for index, row in enumerate(step.rows):
                try:
                    cursor = connection.execute(step.query, row)
                except psycopg.Error as error:
                    raise WriteFailed(step.name, index) from error
                written[step.name] += cursor.rowcount
    return written
