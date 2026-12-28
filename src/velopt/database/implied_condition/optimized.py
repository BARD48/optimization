"""A costly condition and a cheap one that follows from it.

``distance(lat, lon, ...) <= 10`` is a black box: the function has to run for every row, and no
index helps. But whoever is within 10 km is also within a certain band of latitudes, and an index
knows that band. The cheap condition may let too many rows through, never too few; the costly one
then decides about the few that are left.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from typing import Any


class NotImplied(ValueError):
    """The cheap condition would lose a row the exact one accepts. See ``row``, ``parameters``."""

    def __init__(self, row: Mapping[str, Any], parameters: Mapping[str, Any]) -> None:
        super().__init__(f"the implied condition loses {dict(row)} with {dict(parameters)}")
        self.row = dict(row)
        self.parameters = dict(parameters)


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def with_implied(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    *,
    exact: str,
    implied: str,
    order_by: str,
    parameters: Mapping[str, Any] | None = None,
) -> list[Any]:
    """``columns`` of the rows that meet ``exact``, sorted by ``order_by``.

    ``implied`` must be true for every row for which ``exact`` is true, and should be a comparison
    of a bare column that has an index. If it is not implied, rows are lost without an error:
    prove it with :func:`check_implied` in a test.

    Both are SQL written in the program, never text from a user; values go in as ``:name`` through
    ``parameters``. Raises ``ValueError`` for a bad name or no columns.
    """
    if not columns:
        raise ValueError("at least one column")
    source = _quoted(table)
    shown = ", ".join(f"{source}.{_quoted(name)}" for name in columns)
    return connection.execute(
        f"SELECT {shown} FROM {source} WHERE ({implied}) AND ({exact}) "
        f"ORDER BY {source}.{_quoted(order_by)}",
        parameters or {},
    ).fetchall()


def check_implied(
    connection: sqlite3.Connection,
    table: str,
    *,
    exact: str,
    implied: str,
    samples: Iterable[Mapping[str, Any]] = ({},),
) -> int:
    """Look for a row of ``table`` that meets ``exact`` but not ``implied``.

    Every row is tried with every set of parameters in ``samples``. A condition that is NULL does
    not count as met. Raises :class:`NotImplied` with the first counterexample, otherwise returns
    the number of sets tried. This is slow by design and belongs in a test, over data that has the
    borders: smallest and largest values, NULL, and values just at the limit.
    """
    source = _quoted(table)
    cursor = connection.cursor()
    cursor.row_factory = sqlite3.Row
    tried = 0
    for parameters in samples:
        lost = cursor.execute(
            f"SELECT * FROM {source} WHERE ({exact}) AND ({implied}) IS NOT TRUE LIMIT 1",
            parameters,
        ).fetchone()
        if lost is not None:
            raise NotImplied({name: lost[name] for name in lost.keys()}, parameters)  # noqa: SIM118
        tried += 1
    return tried
