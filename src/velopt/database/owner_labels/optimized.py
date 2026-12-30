"""Say who a connection belongs to, so that a full server can be explained.

A PostgreSQL server has one limit for all connections. When it is nearly reached, the list of
sessions shows a hundred equal lines from the same database user. Each connection can carry a
name, though, and the server shows it. Here it is ``service/purpose``, set while connecting, which
costs nothing, and changed when a pooled connection starts to do something else.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg.pq import TransactionStatus

_LONGEST = 63  # bytes, what the server keeps of a name
_LONGEST_SERVICE = 40  # so that there is always room for the purpose

# Without special rights, the state and the kind of other users' sessions are empty.
_SESSIONS = """
SELECT application_name, coalesce(usename, ''), coalesce(nullif(state, ''), 'hidden'), count(*),
       extract(epoch FROM max(clock_timestamp() - state_change))::float8
FROM pg_stat_activity
WHERE coalesce(backend_type, 'client backend') = 'client backend' AND usesysid IS NOT NULL
GROUP BY 1, 2, 3 ORDER BY count(*) DESC, 1, 2, 3"""
_LIMIT = """
SELECT current_setting('max_connections')::int
       - current_setting('superuser_reserved_connections')::int
       - coalesce(current_setting('reserved_connections', true), '0')::int"""


def _clean(text: str) -> str:
    """Only what the server shows as it is: no letters with accents, no spaces, no slash."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9_.:-]+", "-", plain).strip("-")


def owner_label(service: str, purpose: str = "") -> str:
    """``service/purpose`` in at most 63 plain characters. Raises ``ValueError`` without a service.

    Everybody who may log in to the server can read it. Put no names of persons and no secrets
    into it, and nothing that has thousands of values.
    """
    first = _clean(service)[:_LONGEST_SERVICE]
    if not first:
        raise ValueError("the name of the service has no usable character")
    second = _clean(purpose)
    return f"{first}/{second}"[:_LONGEST] if second else first


def labelled_connect(
    conninfo: str, service: str, purpose: str = "", **options: Any
) -> psycopg.Connection[Any]:
    """``psycopg.connect`` for a connection that carries its label from the start.

    The label travels with the login, so there is no additional statement. It replaces an
    ``application_name`` in ``conninfo``.
    """
    return psycopg.connect(conninfo, application_name=owner_label(service, purpose), **options)


def relabel(connection: psycopg.Connection[Any], service: str, purpose: str = "") -> None:
    """Change the label, for example when a connection is taken from a pool.

    If it is the right one already, nothing is sent: the server tells the client each time it
    changes, so the present one is known here. Otherwise it is one statement. Within
    ``connection.pipeline()`` that travels together with the next query, without a round trip of
    its own.

    In an open transaction the change is part of it, and a rollback brings the old label back.
    """
    label = owner_label(service, purpose)
    if connection.info.parameter_status("application_name") == label:
        return
    set_label = "SELECT set_config('application_name', %s, false)"
    if connection.autocommit or connection.info.transaction_status != TransactionStatus.IDLE:
        connection.execute(set_label, (label,))
        return
    connection.autocommit = True  # otherwise this would begin a transaction and leave it open
    try:
        connection.execute(set_label, (label,))
    finally:
        connection.autocommit = False


@dataclass(frozen=True)
class ConnectionGroup:
    """Connections with the same owner, database user and state.

    ``service`` is ``None`` for connections without any label. ``state`` is the server's word,
    such as ``idle`` or ``idle in transaction``, or ``hidden`` if the asking user may not see it;
    ``longest_seconds`` is how long one of them has been in it.
    """

    service: str | None
    purpose: str
    user: str
    state: str
    count: int
    longest_seconds: float | None


@dataclass(frozen=True)
class ConnectionReport:
    """All client connections of the server, in every database, the largest group first.

    ``limit`` is what ordinary users can have, without the places kept for administrators.
    """

    used: int
    limit: int
    groups: list[ConnectionGroup]


def connections_by_owner(connection: psycopg.Connection[Any]) -> ConnectionReport:
    """Count the connections of the whole server by label and state."""
    limit = connection.execute(_LIMIT).fetchall()[0][0]
    groups = []
    for label, user, state, count, seconds in connection.execute(_SESSIONS).fetchall():
        service, _, purpose = label.partition("/")
        groups.append(ConnectionGroup(service or None, purpose, user, state, count, seconds))
    return ConnectionReport(sum(group.count for group in groups), limit, groups)
