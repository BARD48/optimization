"""A total in two levels: items add up to their parents, and the parents to the total.

A total that is counted from the items costs a pass over all of them after every small change.
With a stored sum per parent, a change recomputes the one or two parents it touched, from their
own items, and the total is made from the parents. Nothing is added to or taken from a stored
number, so a repeated or forgotten call cannot make a sum drift for good.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Rollup:
    """What is summed: ``amount`` of the rows of ``items``, for each value of ``parent``.

    ``sums`` names the table that keeps the sums. :func:`create_rollup` makes it.
    """

    items: str
    parent: str
    amount: str
    sums: str


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


@contextmanager
def _all_or_nothing(connection: sqlite3.Connection) -> Iterator[None]:
    """A transaction of its own, or a savepoint when the caller has one open."""
    nested = connection.in_transaction
    try:
        connection.execute("SAVEPOINT rollup" if nested else "BEGIN IMMEDIATE")
        yield
        connection.execute("RELEASE rollup" if nested else "COMMIT")
    except BaseException:
        if connection.in_transaction:  # some errors make SQLite end the transaction by itself
            connection.execute("ROLLBACK TO rollup" if nested else "ROLLBACK")
            if nested:
                connection.execute("RELEASE rollup")
        raise


def _grouped(rollup: Rollup, condition: str = "") -> str:
    # With the table in front: alone, a misspelt name in quotes is a text for SQLite, no error.
    items = _quoted(rollup.items)
    parent, amount = f"{items}.{_quoted(rollup.parent)}", f"{items}.{_quoted(rollup.amount)}"
    return (
        f"SELECT {parent} AS parent, count(*) AS items, coalesce(sum({amount}), 0) AS amount"
        f" FROM {items} {condition} GROUP BY {parent}"
    )


def create_rollup(connection: sqlite3.Connection, rollup: Rollup) -> None:
    """Make the table of sums from the items there are now, and the index a touch needs.

    An existing table of that name is made anew, so this also repairs a rollup after somebody
    changed items without :func:`touch_parents`. Reads all items once. Everything or nothing;
    commits unless a transaction is open.
    """
    sums, index = _quoted(rollup.sums), _quoted(f"{rollup.sums}_items")
    items, parent, amount = map(_quoted, (rollup.items, rollup.parent, rollup.amount))
    with _all_or_nothing(connection):
        connection.execute(f"CREATE INDEX IF NOT EXISTS {index} ON {items} ({parent}, {amount})")
        connection.execute(f"DROP TABLE IF EXISTS {sums}")
        connection.execute(f"CREATE TABLE {sums} AS {_grouped(rollup)}")
        connection.execute(
            f"CREATE UNIQUE INDEX {_quoted(rollup.sums + '_key')} ON {sums} (parent)"
        )


def touch_parents(connection: sqlite3.Connection, rollup: Rollup, parents: Iterable[Any]) -> int:
    """Recompute the sums of ``parents``; return how many different ones there were.

    Name every parent that an insert, an update or a delete touched; for an item that moved, that
    is the old one *and* the new one. ``None`` stands for items without a parent. A parent whose
    last item is gone disappears from the sums.

    Must be called inside the transaction that changed the items, so that nobody ever sees one
    without the other; raises ``sqlite3.ProgrammingError`` when none is open. The caller commits.
    """
    if not connection.in_transaction:
        raise sqlite3.ProgrammingError("call touch_parents in the transaction that changed items")
    touched = [(parent,) for parent in dict.fromkeys(parents)]
    sums = _quoted(rollup.sums)
    condition = f"WHERE {_quoted(rollup.items)}.{_quoted(rollup.parent)} IS ?"
    connection.executemany(f"DELETE FROM {sums} WHERE parent IS ?", touched)
    connection.executemany(f"INSERT INTO {sums} {_grouped(rollup, condition)}", touched)
    return len(touched)


def rollup_total(connection: sqlite3.Connection, rollup: Rollup) -> tuple[int, int | float]:
    """Number of items and the sum of their amounts, read from the parents. ``(0, 0)`` if empty."""
    count, amount = connection.execute(
        f"SELECT coalesce(sum(items), 0), coalesce(sum(amount), 0) FROM {_quoted(rollup.sums)}"
    ).fetchone()
    return count, amount
