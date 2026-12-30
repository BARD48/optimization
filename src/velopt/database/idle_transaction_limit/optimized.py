"""Give transactions that do nothing an end, and check that the limit is really there.

A program opens a transaction, changes a row, and then waits for something else or loses track of
it. The row stays locked, a connection is gone, and old row versions cannot be cleaned up in the
whole database. The server can end such a session by itself, but by default it never does.
"""

from __future__ import annotations

from typing import Any, LiteralString

import psycopg
from psycopg import sql

_NAME = "idle_in_transaction_session_timeout"


class Unguarded(RuntimeError):
    """This session has no limit, or a longer one than the program relies on."""


def _milliseconds(seconds: float) -> int:
    if not 0.001 <= seconds <= 2_147_483:
        raise ValueError("the limit must be between a millisecond and 24 days")
    return round(seconds * 1000)


def guard_role(connection: psycopg.Connection[Any], role: str, seconds: float) -> None:
    """Every *new* session of ``role`` ends when it is idle in a transaction for ``seconds``.

    Sessions that exist keep what they have, so restart the programs or renew their pools. The
    current user must be allowed to alter the role.
    """
    limit = sql.Literal(_milliseconds(seconds))
    connection.execute(
        sql.SQL("ALTER ROLE {} SET {} = {}").format(
            sql.Identifier(role), sql.Identifier(_NAME), limit
        )
    )


def _alone(connection: psycopg.Connection[Any], query: LiteralString, *values: str) -> Any:
    """The first row of one statement, which leaves no transaction open behind it."""
    if connection.autocommit:
        return connection.execute(query, values).fetchone()
    with connection.transaction():
        return connection.execute(query, values).fetchone()


def guard_session(connection: psycopg.Connection[Any], seconds: float) -> None:
    """Set the limit for this session only, for example in a pool's ``configure`` function."""
    limit = str(_milliseconds(seconds))
    _alone(connection, "SELECT set_config(%s, %s, false)", _NAME, limit)


def verify_idle_limit(connection: psycopg.Connection[Any], at_most: float) -> float:
    """Return the limit of this session in seconds, or raise :class:`Unguarded`.

    Run it on a connection that was opened the way the program opens its own: a connection
    string, a pooler or a later ``SET`` can override what was configured for the role.
    """
    row = _alone(connection, "SELECT setting::bigint FROM pg_settings WHERE name = %s", _NAME)
    seconds = (row[0] if row else 0) / 1000
    if seconds == 0:
        raise Unguarded("a forgotten transaction would last for ever in this session")
    if seconds > at_most:
        raise Unguarded(f"the limit is {seconds:g} s, more than {at_most:g} s")
    return seconds
