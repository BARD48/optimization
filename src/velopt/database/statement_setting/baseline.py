"""The usual way: SET before, RESET after."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg import sql


@contextmanager
def session_setting(
    connection: psycopg.Connection[Any], name: str, value: str | float
) -> Iterator[psycopg.Connection[Any]]:
    """``RESET`` goes back to the default of the session, not to the value that was there."""
    connection.execute(
        sql.SQL("SET {} TO {}").format(sql.Identifier(*name.split(".")), sql.Literal(str(value)))
    )
    try:
        yield connection
    finally:
        connection.execute(sql.SQL("RESET {}").format(sql.Identifier(*name.split("."))))
