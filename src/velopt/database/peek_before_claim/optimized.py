"""Poll a job table cheaply: a held connection, a small question, and a claim only when it pays.

Most ticks of a poller find nothing. The usual tick still opens a session and runs the claiming
statement, which must take the write lock before it can find out that there is nothing to do.
Here an idle tick is one read of an ``EXISTS`` with the claim's own condition, on a connection
that stays open, and idle ticks become rarer.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from contextlib import suppress
from typing import Any


class PollingClaimer:
    """Claims jobs from a table, one for each successful ``tick``. For one thread.

    ``ready`` is the SQL condition of a job that may be claimed. It is put into the question
    and, for ``{ready}``, into ``claim``, so the two cannot drift apart. ``claim`` changes one
    row and returns it (``UPDATE ... WHERE id = (SELECT id FROM {table} WHERE {ready} ORDER BY
    ... LIMIT 1) RETURNING ...``). ``table``, ``ready`` and ``claim`` are part of the program and
    must never hold user input; values go through ``parameters``, called once for each tick.

    ``connect`` opens a connection. It is kept between ticks and replaced after an error.
    """

    def __init__(
        self,
        connect: Callable[[], sqlite3.Connection],
        *,
        table: str,
        ready: str,
        claim: str,
        parameters: Callable[[], Mapping[str, Any]] = dict,
        shortest_pause: float = 0.2,
        longest_pause: float = 5.0,
    ) -> None:
        if "{ready}" not in claim:
            raise ValueError("claim must contain {ready}, or it could claim what nobody asked for")
        if not 0 < shortest_pause <= longest_pause:
            raise ValueError("pauses must be positive, the shortest not above the longest")
        self._connect, self._parameters = connect, parameters
        self._peek = f"SELECT EXISTS (SELECT 1 FROM {table} WHERE {ready})"
        self._claim = claim.replace("{ready}", ready).replace("{table}", table)
        self._shortest, self._longest = shortest_pause, longest_pause
        self._connection: sqlite3.Connection | None = None
        #: Seconds to wait before the next tick: short after work, doubled after each idle one.
        self.pause = shortest_pause

    def tick(self) -> tuple[Any, ...] | None:
        """The claimed row, committed, or ``None`` when there was nothing to claim.

        ``None`` can also mean that another worker was faster between the question and the claim.
        A database error is raised; the connection is dropped, and the next tick opens a new one.
        Raises ``ValueError``, and claims nothing, when ``claim`` returns more than one row.
        """
        try:
            row = self._look_and_claim()
        except BaseException:
            self.close()
            self._wait_longer()
            raise
        if row is None:
            self._wait_longer()
        else:
            self.pause = self._shortest
        return row

    def close(self) -> None:
        connection, self._connection = self._connection, None
        if connection is not None:
            with suppress(sqlite3.Error):
                connection.close()

    def _wait_longer(self) -> None:
        self.pause = min(self.pause * 2, self._longest)

    def _look_and_claim(self) -> tuple[Any, ...] | None:
        if self._connection is None:
            self._connection = self._connect()
        parameters = self._parameters()
        # fetchall() ends the statement; a half-read one would keep its snapshot until next time.
        [(work,)] = self._connection.execute(self._peek, parameters).fetchall()
        if not work:
            return None
        with self._connection:  # commits, or rolls back
            rows = self._connection.execute(self._claim, parameters).fetchall()
            if len(rows) > 1:
                raise ValueError(f"claim must take one job, it took {len(rows)}")
        return tuple(rows[0]) if rows else None
