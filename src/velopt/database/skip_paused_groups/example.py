"""A paused customer with many old items, and what a claim costs behind them."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing

from velopt.database.skip_paused_groups import (
    GroupItem,
    baseline,
    claim_next_active,
    create_group_queue,
)


def steps_of(
    connection: sqlite3.Connection, claim: Callable[[sqlite3.Connection], GroupItem | None]
) -> tuple[GroupItem | None, int]:
    ticks: list[int] = []
    connection.set_progress_handler(lambda: ticks.append(1), 10)
    item = claim(connection)
    connection.set_progress_handler(None, 0)
    return item, len(ticks) * 10


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as connection:
        create_group_queue(connection)
        connection.execute("INSERT INTO work_group VALUES ('acme', 1), ('bolt', 0), ('cord', 0)")
        items = [("acme", f"old {n}") for n in range(20_000)]
        items += [("bolt", "invoice 1"), ("cord", "letter 1"), ("bolt", "invoice 2")]
        connection.executemany("INSERT INTO work_item (group_name, payload) VALUES (?, ?)", items)
        connection.commit()
        for name, claim in (("by age", baseline.claim_by_age), ("groups first", claim_next_active)):
            item, steps = steps_of(connection, claim)
            print(f"{name:<13} {item}, about {steps} steps")
        connection.execute("UPDATE work_group SET paused = 0")
        connection.commit()
        print(f"acme is open: {claim_next_active(connection)}")


if __name__ == "__main__":
    main()
