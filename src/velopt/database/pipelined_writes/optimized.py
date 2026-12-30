"""Write a parent, its children and their details in few round trips.

Rows of different tables cannot share one ``INSERT``, so programs send them one by one and wait
for each answer. The answers are never looked at, except to see that nothing failed. In pipeline
mode the statements are sent one after the other without waiting, and the answers are read
together. The server still runs them in order, so a parent is there before its children.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import islice
from typing import Any, LiteralString

import psycopg
from psycopg import sql


@dataclass(frozen=True)
class Step:
    """One statement and the rows it runs for. ``name`` is used in results and errors."""

    name: str
    query: LiteralString | sql.Composed
    rows: Iterable[Sequence[Any]]


class WriteFailed(RuntimeError):
    """A row was refused and everything was rolled back. The server's error is ``__cause__``."""

    def __init__(self, step: str, index: int) -> None:
        super().__init__(f"row {index} of {step!r} failed (the first is row 0)")
        self.step = step
        self.index = index


def write_family(
    connection: psycopg.Connection[Any], steps: Iterable[Step], *, batch: int = 500
) -> dict[str, int]:
    """Run every step's statement for each of its rows, in order, in one transaction.

    Put parents before children. The keys that connect them must be known beforehand: make them
    in the program (UUIDs), or take them from :func:`reserve_ids`. Returns the number of rows
    written for each step; ``ON CONFLICT DO NOTHING`` counts only those that were new.

    ``batch`` statements share one round trip; it limits the memory for answers. On an error
    everything is rolled back and :class:`WriteFailed` names the row. Inside an open transaction
    a savepoint is used, so that transaction can go on.
    """
    if batch < 1:
        raise ValueError("batch must be at least 1")
    written: dict[str, int] = {}

    def statements() -> Iterable[tuple[Step, int, Sequence[Any]]]:
        for step in steps:
            if step.name in written:
                raise ValueError(f"two steps are named {step.name!r}")
            written[step.name] = 0
            for index, row in enumerate(step.rows):
                yield step, index, row

    waiting = iter(statements())
    with connection.transaction():
        while chunk := list(islice(waiting, batch)):
            cursors: list[psycopg.Cursor[Any]] = []
            try:
                with connection.pipeline():
                    for step, _, row in chunk:
                        cursors.append(connection.cursor())
                        cursors[-1].execute(step.query, row)
            except psycopg.Error as error:
                # Answers arrive in order: the first statement without a good one has failed, and
                # the server skipped all after it.
                bad = next((n for n, c in enumerate(cursors) if c.pgresult is None), None)
                if bad is None:
                    raise
                raise WriteFailed(chunk[bad][0].name, chunk[bad][1]) from error
            for (step, _, _), cursor in zip(chunk, cursors, strict=True):
                written[step.name] += cursor.rowcount
    return written


def reserve_ids(
    connection: psycopg.Connection[Any], table: str, column: str, count: int
) -> list[int]:
    """``count`` new values for a ``serial`` or identity column, in one round trip.

    They are used up even when the transaction rolls back, like every value of a sequence.
    """
    if count < 0:
        raise ValueError("count must not be negative")
    query = "SELECT nextval(pg_get_serial_sequence(%s, %s)) FROM generate_series(1, %s)"
    name = sql.Identifier(*table.split(".")).as_string(connection)
    ids = [key for (key,) in connection.execute(query, (name, column, count))]
    if None in ids:
        raise ValueError(f"{table}.{column} has no sequence")
    return ids
