"""Statement time limits that belong to the role, and a check that they arrived.

By default a statement may run for ever, also when nobody waits for it any more. One limit for
the whole server does not work: what is right for a web request cuts every index build in half.
The kinds of work differ by who does them, so each role gets a limit of its own, and maintenance
has a role with a long one. (``database.idle_transaction_limit`` is the counterpart for
transactions that do nothing.)
"""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg import sql


class TimeLimitMissing(RuntimeError):
    """Statements in this session have no time limit, or a longer one than expected."""


def limit_role(
    connection: psycopg.Connection[Any],
    role: str,
    seconds: float | None,
    *,
    database: str | None = None,
) -> None:
    """Statements in *new* sessions of ``role`` are cancelled after ``seconds``.

    With ``database`` this holds in that database only, and there it wins over the general one.
    ``None`` takes the limit of the role away again. Sessions that exist keep what they have, so
    renew the pools. The current user must be allowed to alter the role.

    Raises ``ValueError`` for a role that cannot log in, because such settings are not inherited
    by its members and would have no effect, and for a limit below a millisecond.
    """
    row = connection.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname = %s", (role,))
    found = row.fetchone()
    if found is None:
        raise ValueError(f"there is no role {role}")
    if not found[0]:
        raise ValueError(f"{role} cannot log in; limit the roles that are its members")
    if seconds is not None and not 0.001 <= seconds <= 2_147_483:
        raise ValueError("the limit must be between a millisecond and 24 days")
    where = sql.SQL("IN DATABASE {}").format(sql.Identifier(database)) if database else sql.SQL("")
    change = (
        sql.SQL("RESET statement_timeout")
        if seconds is None
        else sql.SQL("SET statement_timeout = {}").format(sql.Literal(round(seconds * 1000)))
    )
    connection.execute(sql.SQL("ALTER ROLE {} {} {}").format(sql.Identifier(role), where, change))


def verify_time_limit(connection: psycopg.Connection[Any], at_most: float) -> float:
    """Return this session's limit in seconds, or raise :class:`TimeLimitMissing`.

    Call it at the start of a program, on a connection that was opened like all the others. The
    text of the error says where the present value comes from: ``user`` is what
    :func:`limit_role` sets, ``client`` is the connection string, ``session`` a later ``SET``.
    """
    query = "SELECT setting::bigint, source FROM pg_settings WHERE name = 'statement_timeout'"
    if connection.autocommit:
        rows = connection.execute(query).fetchall()
    else:
        with connection.transaction():  # leaves nothing open behind it
            rows = connection.execute(query).fetchall()
    milliseconds, source = rows[0]
    if milliseconds == 0:
        raise TimeLimitMissing(f"statements may run for ever here (source: {source})")
    if milliseconds > at_most * 1000:
        raise TimeLimitMissing(
            f"the limit is {milliseconds / 1000:g} s and not at most {at_most:g} s"
            f" (source: {source})"
        )
    return float(milliseconds / 1000)
