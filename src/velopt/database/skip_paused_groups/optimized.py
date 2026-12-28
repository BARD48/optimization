"""A queue whose items belong to groups that can be paused.

"The oldest waiting item of a group that is not paused" reads naturally as a walk through the
waiting items in order of age, with a look at each one's group. If a group with a hundred
thousand old items is paused, every claim walks over all of them. Asked the other way round, the
question starts with the few groups: for each open one, an index knows its oldest waiting item,
and the oldest of those is the answer. It is the same item.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

_CREATE = (
    """
    CREATE TABLE work_group (
        name TEXT PRIMARY KEY NOT NULL,
        paused INTEGER NOT NULL DEFAULT 0
    ) WITHOUT ROWID
    """,
    """
    CREATE TABLE work_item (
        id INTEGER PRIMARY KEY,
        group_name TEXT NOT NULL REFERENCES work_group (name),
        payload TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'waiting'
    )
    """,
    # Holds the waiting items only, so it stays small however many are done.
    "CREATE INDEX work_item_waiting ON work_item (group_name, id) WHERE state = 'waiting'",
)

# min() over the index is one search. A group without waiting items gives NULL and is left out.
_CLAIM = """
UPDATE work_item SET state = 'running' WHERE id = (
    SELECT min(oldest) FROM (
        SELECT (
            SELECT min(id) FROM work_item WHERE group_name = work_group.name AND state = 'waiting'
        ) AS oldest
        FROM work_group WHERE NOT paused
    )
) RETURNING id, group_name, payload"""


@dataclass(frozen=True)
class GroupItem:
    """A claimed item."""

    id: int
    group: str
    payload: str


def create_group_queue(connection: sqlite3.Connection) -> None:
    """Create the tables ``work_group`` and ``work_item`` and the index the claim needs.

    Commits unless a transaction is open; then the caller does.
    """
    nested = connection.in_transaction
    if not nested:
        connection.execute("BEGIN IMMEDIATE")
    try:
        for statement in _CREATE:
            connection.execute(statement)
    except BaseException:
        if not nested:
            connection.rollback()
        raise
    if not nested:
        connection.commit()


def claim_next_active(connection: sqlite3.Connection) -> GroupItem | None:
    """Mark the oldest waiting item of all groups that are not paused, and return it.

    ``None`` means that no open group has a waiting item. The order is that of the item's number
    across all open groups, so pausing changes nothing for the others, and the old items of a
    group are next as soon as it is opened again.

    One statement finds and marks the item under SQLite's write lock: two workers never get the
    same one. Commits unless a transaction is open. Raises ``sqlite3.OperationalError`` when the
    write lock is not free within the connection's timeout.
    """
    nested = connection.in_transaction
    try:
        rows = connection.execute(_CLAIM).fetchall()
        if not nested:
            connection.commit()
    except BaseException:
        if not nested:
            connection.rollback()
        raise
    return GroupItem(*rows[0]) if rows else None
