"""Keep the planner from hashing a whole table for a check that few rows need.

``WHERE public OR EXISTS (SELECT ... WHERE share.document = document.id)`` can be answered in two
ways: look into the index of ``share`` for each document, or read all of ``share`` into a hash
table once. The planner compares the two as if every document were checked. It does not take
into account that ``LIMIT 20`` may end the query after the first twenty.

There is no hint for one operator in PostgreSQL, but a hash table must fit into the memory that a
query may use, and with very little of it the table of that size is not an option. This module
gives one statement that little memory, and takes hash joins away from it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from typing import Any, LiteralString

import psycopg
from psycopg.pq import TransactionStatus

# 64 kB is the least that the server accepts.
_SET = """
SELECT set_config('work_mem', '64kB', true), set_config('hash_mem_multiplier', '1', true),
       set_config('enable_hashjoin', 'off', true)"""
_READ = """
SELECT current_setting('work_mem'), current_setting('hash_mem_multiplier'),
       current_setting('enable_hashjoin')"""
_RESTORE = """
SELECT set_config('work_mem', %s, true), set_config('hash_mem_multiplier', %s, true),
       set_config('enable_hashjoin', %s, true)"""


def _run(
    connection: psycopg.Connection[Any], query: LiteralString, params: Sequence[Any]
) -> list[tuple[Any, ...]]:
    """Run ``query`` under the three settings, in a transaction or in a savepoint."""
    inner = connection.info.transaction_status != TransactionStatus.IDLE
    with connection.transaction():
        before = connection.execute(_READ).fetchone() if inner else None
        connection.execute(_SET)
        # Never prepared: a stored plan would ignore the settings, or carry their effect into
        # later executions of the same text.
        cursor = connection.execute(query, params or None, prepare=False)
        rows = cursor.fetchall() if cursor.description else []
        if before is not None:  # otherwise the end of the transaction is the end of the settings
            connection.execute(_RESTORE, before)
    return rows


def probe_by_key(
    connection: psycopg.Connection[Any], query: LiteralString, params: Sequence[Any] = ()
) -> list[tuple[Any, ...]]:
    """The rows of ``query``, planned without large hash tables and without hash joins.

    The rows are the same ones as without this, only the way to them differs; in which order they
    come is as always up to ``ORDER BY``. It is meant for a query with a small ``LIMIT`` that an
    index delivers in order. Without one it is usually slower than the planner's own choice, and
    whether to use it is the decision of the caller: compare the two with your data.

    The call is a transaction, or a savepoint in one that is open. Afterwards all settings are as
    they were, also when the query fails.
    """
    return _run(connection, query, params)


def hashed_relations(
    connection: psycopg.Connection[Any],
    query: LiteralString,
    params: Sequence[Any] = (),
    *,
    keyed: bool = False,
) -> list[str]:
    """The tables that ``query`` would read into a hash table. The query is planned, not run.

    With ``keyed=True`` it is planned the way :func:`probe_by_key` runs it. If this names a table
    without ``keyed`` and none with it, the change does what it is meant to do.
    """
    explain = "EXPLAIN (FORMAT JSON) " + query
    if keyed:
        rows = _run(connection, explain, params)
    else:
        rows = connection.execute(explain, params or None, prepare=False).fetchall()
    plan = rows[0][0][0]["Plan"]
    # A hashed subplan is written in the filter that uses it, and its scan is a node elsewhere.
    subplans = set(re.findall(r"hashed (SubPlan \d+)", str(plan)))
    hashed = set()
    for node in _nodes(plan):
        if node["Node Type"] == "Hash" or node.get("Subplan Name") in subplans:
            hashed |= {part["Relation Name"] for part in _nodes(node) if "Relation Name" in part}
    return sorted(hashed)


def _nodes(plan: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield plan
    for part in plan.get("Plans", ()):
        yield from _nodes(part)
