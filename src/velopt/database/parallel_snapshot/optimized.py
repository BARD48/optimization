"""Export tables with several connections that all see the same moment.

A second connection normally sees a later state of the database than the first, so tables read by
different connections do not fit together. PostgreSQL can hand the view of one transaction to
others: the first one exports its snapshot, the others start with it. That works as long as the
first transaction is open, so it stays open until everybody is done.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager, contextmanager
from threading import Event
from typing import IO, Any

import psycopg
from psycopg import IsolationLevel, sql


class _Stopped(Exception):
    """Another reader has failed, so this one gives up."""


@contextmanager
def _reading(connect: Callable[[], psycopg.Connection[Any]]) -> Iterator[psycopg.Connection[Any]]:
    connection = connect()
    try:
        connection.autocommit = False
        connection.isolation_level = IsolationLevel.REPEATABLE_READ
        connection.read_only = True
        yield connection
    finally:
        connection.close()  # it has only read, so there is nothing to commit


def _copy(
    connection: psycopg.Connection[Any],
    name: sql.Identifier,
    sink: AbstractContextManager[IO[bytes]],
    stop: Event,
) -> int:
    query = sql.SQL("COPY (TABLE {}) TO STDOUT").format(name)
    with connection.cursor() as cursor:
        with sink as out, cursor.copy(query) as copy:
            for chunk in copy:
                if stop.is_set():
                    raise _Stopped
                out.write(chunk)
        return cursor.rowcount


def export_tables(
    connect: Callable[[], psycopg.Connection[Any]],
    tables: Sequence[str],
    open_sink: Callable[[str], AbstractContextManager[IO[bytes]]],
    *,
    readers: int = 4,
) -> dict[str, int]:
    """Copy every table into its sink, ``readers`` at a time, and return the numbers of rows.

    ``connect`` opens a connection; it is called once for each reader and the connections are
    closed at the end. ``open_sink(table)`` returns a context manager for something with a
    ``write`` for bytes, such as ``open(path, "wb")``. Both are called from several threads. The
    largest tables are read first, so that none of them is left for the end. A table may be named
    ``schema.table``.

    When anything fails the other readers stop, all connections are closed and the first error is
    raised. The sinks that were open see an exception as well.
    """
    if readers < 1:
        raise ValueError("readers must be at least 1")
    if len(set(tables)) < len(tables):
        raise ValueError("a table is named twice")
    if not tables:
        return {}
    names = {table: sql.Identifier(*table.split(".")) for table in tables}
    rows: dict[str, int] = {}
    errors: list[Exception] = []
    stop = Event()

    with _reading(connect) as first:
        # The lock comes before the snapshot: a table emptied by TRUNCATE in between would look
        # empty to a snapshot that is older.
        every = sql.SQL(", ").join(names.values())
        first.execute(sql.SQL("LOCK TABLE {} IN ACCESS SHARE MODE").format(every))
        ((snapshot,),) = first.execute("SELECT pg_export_snapshot()").fetchall()
        size = {
            table: first.execute(
                "SELECT pg_table_size(%s::regclass)", (name.as_string(first),)
            ).fetchall()
            for table, name in names.items()
        }
        waiting = deque(sorted(tables, key=size.__getitem__, reverse=True))

        def read(connection: psycopg.Connection[Any]) -> None:
            while not stop.is_set():
                try:
                    table = waiting.popleft()
                except IndexError:
                    return
                rows[table] = _copy(connection, names[table], open_sink(table), stop)

        def attach() -> None:
            with _reading(connect) as connection:
                connection.execute(
                    sql.SQL("SET TRANSACTION SNAPSHOT {}").format(sql.Literal(snapshot))
                )
                read(connection)

        def guarded(work: Callable[[], None]) -> None:
            try:
                work()
            except _Stopped:
                return
            except Exception as error:
                errors.append(error)
                stop.set()

        others = min(readers, len(tables)) - 1
        # Leaving the block waits for the other readers; only then the first transaction ends.
        with ThreadPoolExecutor(max(others, 1), thread_name_prefix="export") as threads:
            try:
                for _ in range(others):
                    threads.submit(guarded, attach)
                guarded(lambda: read(first))
            except BaseException:  # such as Ctrl+C in this thread
                stop.set()
                raise
    if errors:
        raise errors[0]
    return {table: rows[table] for table in tables}
