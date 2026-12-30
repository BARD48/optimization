"""Find the rows in which two copies of a table differ without moving the rows.

Each side computes a digest of every row and adds the digests of a range of keys up to one
number. Two equal numbers mean equal ranges, and nothing else of them has to travel. Only for a
range whose numbers differ are the keys and the digests of its rows fetched and compared.

Adding, modulo 2**128, makes the order in which a side reads its rows irrelevant. Combining with
XOR would do that too, but two equal rows would cancel each other out, and a table with a row
twice too often would look right.
"""

from __future__ import annotations

import sqlite3
import struct
from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import blake2b
from typing import Any

_MODULUS = 1 << 128


@dataclass(frozen=True)
class RangeDigest:
    """The rows whose key is at least ``start``, up to the next range. ``None``: from the first."""

    start: Any
    rows: int
    digest: str


@dataclass(frozen=True)
class Differences:
    """Keys that only the left table has, only the right one, or both with other values.

    ``rows_sent`` counts the result rows that left either database.
    """

    missing: list[Any]
    extra: list[Any]
    changed: list[Any]
    rows_sent: int


def _digest(*values: Any) -> int:
    """A number for a row. Type and length go in with each value: 1, 1.0, "1" and NULL differ."""
    state = blake2b(digest_size=16)
    for value in values:
        if value is None:
            tag, body = b"n", b""
        elif isinstance(value, str):
            tag, body = b"t", value.encode("utf-8", "surrogatepass")
        elif isinstance(value, bytes):
            tag, body = b"b", value
        elif isinstance(value, float):
            tag, body = b"r", struct.pack(">d", value)
        else:
            tag, body = b"i", b"%d" % value
        state.update(tag + len(body).to_bytes(8, "big") + body)
    return int.from_bytes(state.digest(), "big")


def _row_digest(*values: Any) -> str:
    return f"{_digest(*values):032x}"


class _Sum:
    """The aggregate that the database calls for each row of a range."""

    def __init__(self) -> None:
        self.total = 0

    def step(self, *values: Any) -> None:
        self.total += _digest(*values)

    def finalize(self) -> str:
        return f"{self.total % _MODULUS:032x}"


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def _columns(table: str, columns: Sequence[str]) -> str:
    if not columns:
        raise ValueError("at least one column")
    return ", ".join(f"{_quoted(table)}.{_quoted(column)}" for column in columns)


def _ranges(table: str, key: str, starts: Sequence[Any]) -> Iterator[tuple[Any, str, list[Any]]]:
    """Condition and parameters of each range; together they cover every row exactly once."""
    name = f"{_quoted(table)}.{_quoted(key)}"
    for start, end in zip([None, *starts], [*starts, None], strict=True):
        parts, values = [], []
        if start is not None:
            parts.append(f"{name} >= ?")
            values.append(start)
        if end is not None:
            parts.append(f"{name} < ?")
            values.append(end)
        condition = " AND ".join(parts) or "1"
        if start is None:  # NULL is in no range of keys, so the first one takes it
            condition = f"({condition}) OR {name} IS NULL"
        yield start, condition, values


@contextmanager
def _one_state(connection: sqlite3.Connection) -> Iterator[None]:
    """All reads of the block see the same state of the database."""
    nested = connection.in_transaction
    if not nested:
        connection.execute("BEGIN")
    try:
        yield
    finally:
        if not nested:
            connection.rollback()  # nothing was written


def range_starts(
    connection: sqlite3.Connection, table: str, key: str, rows_per_range: int = 1000
) -> list[Any]:
    """Keys that cut the table into ranges of about ``rows_per_range`` rows."""
    if rows_per_range < 1:
        raise ValueError("rows_per_range must be at least 1")
    name = f"{_quoted(table)}.{_quoted(key)}"
    rows = connection.execute(
        f"SELECT DISTINCT start FROM (SELECT {name} AS start, row_number() OVER (ORDER BY {name})"
        f" AS place FROM {_quoted(table)} WHERE {name} IS NOT NULL)"
        " WHERE place > 1 AND (place - 1) % ? = 0 ORDER BY start",
        (rows_per_range,),
    )
    return [start for (start,) in rows]


def table_digest(
    connection: sqlite3.Connection,
    table: str,
    key: str,
    columns: Sequence[str],
    starts: Sequence[Any] = (),
) -> list[RangeDigest]:
    """One digest for each range of ``key``; without ``starts`` one for the whole table.

    Both sides must be given the same ``starts``. The digest covers the values and types of
    ``columns``, in this order, and does not depend on the order of the rows. Every row counts,
    equal ones as often as they occur.
    """
    selected = _columns(table, columns)
    connection.create_aggregate("velopt_rows_digest", -1, _Sum)  # type: ignore[arg-type]
    with _one_state(connection):
        digests = []
        for start, condition, values in _ranges(table, key, starts):
            rows, digest = connection.execute(
                f"SELECT count(*), velopt_rows_digest({selected}) FROM {_quoted(table)}"
                f" WHERE {condition}",
                values,
            ).fetchone()
            digests.append(RangeDigest(start, rows, digest or "0" * 32))
    return digests


def compare_tables(
    left: sqlite3.Connection,
    right: sqlite3.Connection,
    table: str,
    key: str,
    columns: Sequence[str],
    *,
    rows_per_range: int = 1000,
) -> Differences:
    """Find the keys whose rows differ between two copies of ``table``.

    ``key`` need not be unique: rows with the same key are compared as a set that counts repeats.
    ``columns`` are compared by value and type; the key is always one of them. The keys come in
    the order of the table. Each side is read in one transaction, unless the caller has one open.

    Raises ``ValueError`` for a bad name, no columns or a range size below 1.
    """
    if key not in columns:
        columns = [key, *columns]
    selected, name = _columns(table, columns), f"{_quoted(table)}.{_quoted(key)}"
    with _one_state(left), _one_state(right):
        starts = range_starts(left, table, key, rows_per_range)
        ours = table_digest(left, table, key, columns, starts)
        theirs = table_digest(right, table, key, columns, starts)
        sent = len(starts) + len(ours) + len(theirs)
        missing: list[Any] = []
        extra: list[Any] = []
        changed: list[Any] = []
        ranges = _ranges(table, key, starts)
        for one, other, (_, condition, values) in zip(ours, theirs, ranges, strict=True):
            if one == other:
                continue
            sides: list[dict[Any, Counter[str]]] = []
            for connection in (left, right):
                rows: dict[Any, Counter[str]] = {}
                connection.create_function("velopt_row_digest", -1, _row_digest)
                for found, digest in connection.execute(
                    f"SELECT {name}, velopt_row_digest({selected}) FROM {_quoted(table)}"
                    f" WHERE {condition} ORDER BY {name}",
                    values,
                ):
                    rows.setdefault(found, Counter())[digest] += 1
                    sent += 1
                sides.append(rows)
            mine, yours = sides
            missing += [found for found in mine if found not in yours]
            extra += [found for found in yours if found not in mine]
            changed += [found for found in mine if found in yours and mine[found] != yours[found]]
    return Differences(missing, extra, changed, sent)
