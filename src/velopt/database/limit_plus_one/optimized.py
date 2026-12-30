"""A capped result that says whether it was cut.

``LIMIT 100`` returns 100 rows and keeps quiet about the rest. Counting all matches to find out
does the whole work of the query again. One row more than wanted answers the same question.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any, NamedTuple


class Capped(NamedTuple):
    """At most ``cap`` rows, and whether the query has ``more``."""

    rows: list[Any]
    more: bool


def fetch_capped(
    connection: sqlite3.Connection,
    sql: str,
    parameters: Mapping[str, Any] | None = None,
    *,
    cap: int,
) -> Capped:
    """The first ``cap`` rows of the query ``sql`` and whether there are others behind them.

    ``sql`` is one ``SELECT`` without a ``LIMIT`` and without a semicolon; one that has either
    causes an error of ``sqlite3``, it is not cut wrongly. Sort it by something unique, or it is
    open which rows are left out. It is written in the program, never text from a user; values go
    in as ``:name`` through ``parameters``, where ``velopt_cap`` is taken.

    ``cap=0`` returns no rows and tells whether there are any. A negative cap is a ``ValueError``.
    """
    if cap < 0:
        raise ValueError("cap must not be negative")
    # On a line of its own, so that a comment at the end of the query cannot swallow it.
    rows = connection.execute(
        f"{sql}\nLIMIT :velopt_cap", {**(parameters or {}), "velopt_cap": cap + 1}
    ).fetchall()
    return Capped(rows[:cap], len(rows) > cap)
