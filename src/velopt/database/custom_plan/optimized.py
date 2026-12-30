"""Decide for one call whether the server plans the query for its values.

A prepared query is planned for its values at first. Then the server compares: when a plan that
ignores the values looks no more expensive, it keeps that one *generic* plan. The comparison uses
the values seen so far. When they were common ones and the next is rare, the generic plan can walk
through the whole table where an index would give a few rows. ``plan_cache_mode`` turns the choice
off, here for a single call.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal, LiteralString

import psycopg
from psycopg.pq import TransactionStatus

_MODES = {"custom": "force_custom_plan", "generic": "force_generic_plan"}
_SET = "SELECT set_config('plan_cache_mode', %s, true)"
# The old value is read in a step of its own, so it is surely read before it is changed.
_SWAP = """
WITH before AS MATERIALIZED (SELECT current_setting('plan_cache_mode') AS value)
SELECT value, set_config('plan_cache_mode', %s, true) FROM before"""


def run_with_plan(
    connection: psycopg.Connection[Any],
    query: LiteralString,
    params: Sequence[Any] = (),
    *,
    plan: Literal["custom", "generic"] = "custom",
) -> list[tuple[Any, ...]]:
    """The rows of ``query``, planned for these values or with the one generic plan.

    ``plan="custom"`` plans anew on every call, for ``params``. ``plan="generic"`` plans once and
    reuses it from the first call on. The query is prepared in both cases. The choice also holds
    for the queries inside functions that ``query`` calls.

    The call is a transaction of its own, or a savepoint in one that is open already. Afterwards
    the session has the mode it had before, also when the query fails. On an idle connection in
    autocommit mode all of it is one round trip.
    """
    if plan not in _MODES:
        raise ValueError(f"plan must be one of {', '.join(_MODES)}")
    mode = _MODES[plan]
    inner = connection.info.transaction_status != TransactionStatus.IDLE
    if not inner and connection.autocommit and psycopg.Pipeline.is_supported():
        # What is sent together is one transaction, so the setting ends with it.
        with connection.pipeline():
            connection.execute(_SET, (mode,))
            cursor = connection.execute(query, params, prepare=True)
        return cursor.fetchall() if cursor.description else []
    with connection.transaction():
        old = connection.execute(_SWAP if inner else _SET, (mode,)).fetchone()
        cursor = connection.execute(query, params, prepare=True)
        rows = cursor.fetchall() if cursor.description else []
        if inner and old:  # otherwise the end of the transaction is the end of the setting
            connection.execute(_SET, (old[0],))
    return rows
