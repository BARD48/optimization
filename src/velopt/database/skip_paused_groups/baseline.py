"""The usual way: walk the waiting items by age and test the group of each."""

from __future__ import annotations

import sqlite3

from velopt.database.skip_paused_groups.optimized import GroupItem

_CLAIM = """
UPDATE work_item SET state = 'running' WHERE id = (
    SELECT work_item.id FROM work_item
    JOIN work_group ON work_group.name = work_item.group_name
    WHERE work_item.state = 'waiting' AND NOT work_group.paused
    ORDER BY work_item.id LIMIT 1
) RETURNING id, group_name, payload"""


def create_order_index(connection: sqlite3.Connection) -> None:
    """The index that suits this claim: the waiting items by age."""
    with connection:
        connection.execute("CREATE INDEX work_item_age ON work_item (id) WHERE state = 'waiting'")


def claim_by_age(connection: sqlite3.Connection) -> GroupItem | None:
    """Quick while the oldest items may be claimed, slow behind those that may not."""
    with connection:
        rows = connection.execute(_CLAIM).fetchall()
    return GroupItem(*rows[0]) if rows else None
