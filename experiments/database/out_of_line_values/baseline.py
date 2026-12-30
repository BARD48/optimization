"""The usual way: the server decides for each row what is compressed and what is moved out."""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg import sql


def store_as_the_server_likes(connection: psycopg.Connection[Any], table: str, column: str) -> None:
    """The default for long texts: compress first, and move out only what is still too long."""
    connection.execute(
        sql.SQL(
            "ALTER TABLE {} ALTER COLUMN {} SET STORAGE EXTENDED, RESET (toast_tuple_target)"
        ).format(sql.Identifier(*table.split(".")), sql.Identifier(column))
    )
