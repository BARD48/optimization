"""Move rows between two PostgreSQL databases as the servers write them.

A program that selects rows here and inserts them there turns every value into a Python object
and back again, although nobody looks at one. ``COPY`` in binary is a stream of bytes that one
server writes and the other reads; the program only has to pass blocks on. Because nothing in
the stream says which column it is meant for, the two tables are compared first.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg import sql

_COLUMNS = """
SELECT a.attname, t.typname, a.atttypmod
FROM pg_attribute a JOIN pg_type t ON t.oid = a.atttypid
WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped AND a.attgenerated = ''
ORDER BY a.attnum"""


class TablesDiffer(ValueError):
    """The columns do not fit together, or not every row arrived. Nothing was written."""


@dataclass(frozen=True)
class Piped:
    """What went through: rows as both servers counted them, and bytes."""

    rows: int
    bytes: int


def _columns(connection: psycopg.Connection[Any], table: sql.Identifier) -> dict[str, Any]:
    """Name to type of every column that can be written. Generated ones cannot."""
    rows = connection.execute(_COLUMNS, (table.as_string(connection),)).fetchall()
    return {row[0]: tuple(row[1:]) for row in rows}


def _agreed(
    source: dict[str, Any], target: dict[str, Any], columns: Sequence[str] | None
) -> list[str]:
    """The columns to copy, in one order for both sides, or :class:`TablesDiffer`."""
    wanted = list(source if columns is None else columns)
    if not wanted or len(set(wanted)) != len(wanted):
        raise TablesDiffer("there must be columns to copy, each of them once")
    problems = [f"the source has no column {name}" for name in wanted if name not in source]
    problems += [f"the target has no column {name}" for name in wanted if name not in target]
    if columns is None:
        problems += [f"only the target has {name}" for name in target if name not in source]
    for name in wanted:
        ours, theirs = source.get(name), target.get(name)
        if ours and theirs and ours != theirs:
            problems.append(f"{name} is {ours[0]} here and {theirs[0]} there, or of another size")
    if problems:
        raise TablesDiffer("; ".join(problems))
    return wanted


def pipe_table(
    source: psycopg.Connection[Any],
    target: psycopg.Connection[Any],
    table: str,
    *,
    target_table: str | None = None,
    columns: Sequence[str] | None = None,
    block_bytes: int = 1 << 17,
) -> Piped:
    """Append all rows of ``table`` in ``source`` to the table of that name in ``target``.

    The names may carry a schema (``schema.table``); ``source`` may also have a view there. All
    columns are copied by name, whatever their order, except generated ones, which the target
    computes itself. Without ``columns`` both tables must have the same ones. Types must be equal
    down to their size.

    The rows are those of one moment, because one statement reads them. All of them arrive or
    none: an error on either side ends both statements, is raised, and leaves the target as it
    was. Both connections can be used again, unless one was cut. Inside a transaction of the
    caller the target's part is a savepoint of it.

    Raises :class:`TablesDiffer` before anything is copied when the columns do not fit, and
    afterwards when the two servers counted different numbers of rows.
    """
    if source is target:
        raise ValueError("source and target must be two connections")
    if block_bytes < 1:
        raise ValueError("block_bytes must be at least 1")
    here = sql.Identifier(*table.split("."))
    there = sql.Identifier(*(target_table or table).split("."))
    with source.transaction(), target.transaction():
        # Text travels in the encoding of the connection, and nobody converts it on the way.
        encodings = [side.info.parameter_status("client_encoding") for side in (source, target)]
        if encodings[0] != encodings[1]:
            raise TablesDiffer(f"the connections use {encodings[0]} and {encodings[1]}")
        agreed = _agreed(_columns(source, here), _columns(target, there), columns)
        names = sql.SQL(", ").join(map(sql.Identifier, agreed))
        read = sql.SQL("COPY (SELECT {} FROM {}) TO STDOUT (FORMAT BINARY)").format(names, here)
        write = sql.SQL("COPY {} ({}) FROM STDIN (FORMAT BINARY)").format(there, names)
        total = 0
        with source.cursor() as reader, target.cursor() as writer:
            with reader.copy(read) as outgoing, writer.copy(write) as incoming:
                # The server sends row by row. Small rows are put together, so that not each of
                # them becomes a call and a packet of its own.
                block = bytearray()
                for piece in outgoing:
                    block += piece
                    if len(block) >= block_bytes:
                        incoming.write(bytes(block))
                        total += len(block)
                        block.clear()
                incoming.write(bytes(block))
                total += len(block)
            if reader.rowcount != writer.rowcount:
                raise TablesDiffer(
                    f"{reader.rowcount} rows were read, {writer.rowcount} were written"
                )
            return Piped(writer.rowcount, total)
