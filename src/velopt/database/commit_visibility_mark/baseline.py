"""The usual way: number the writes, and remember the highest number that was seen."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import psycopg
from psycopg import sql


def number_changes(connection: psycopg.Connection[Any], table: str) -> None:
    """A column ``version`` that every write fills from one sequence."""
    with connection.transaction():
        connection.execute(
            sql.SQL(
                "CREATE SEQUENCE {sequence};"
                " ALTER TABLE {table} ADD COLUMN version bigint;"
                " CREATE FUNCTION {function}() RETURNS trigger LANGUAGE plpgsql AS"
                " $$ BEGIN NEW.version := nextval(TG_ARGV[0]); RETURN NEW; END $$;"
                " CREATE TRIGGER number BEFORE INSERT OR UPDATE ON {table}"
                " FOR EACH ROW EXECUTE FUNCTION {function}({argument})"
            ).format(
                table=sql.Identifier(table),
                sequence=sql.Identifier(f"{table}_version"),
                function=sql.Identifier(f"{table}_number"),
                argument=sql.Literal(f"{table}_version"),
            )
        )


def position(connection: psycopg.Connection[Any], table: str) -> int:
    """The highest number among the rows that can be seen. Lower ones may still be on the way."""
    query = sql.SQL("SELECT coalesce(max(version), 0) FROM {}").format(sql.Identifier(table))
    return int(connection.execute(query).fetchall()[0][0])


def changed_after(
    connection: psycopg.Connection[Any], table: str, columns: Sequence[str], position: int
) -> list[tuple[Any, ...]]:
    query = sql.SQL("SELECT {} FROM {} WHERE version > %s").format(
        sql.SQL(", ").join(map(sql.Identifier, columns)), sql.Identifier(table)
    )
    return connection.execute(query, (position,)).fetchall()
