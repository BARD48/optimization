"""Claims from a queue in which the oldest items belong to paused groups."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.skip_paused_groups import baseline, optimized

CLAIMS = 10
Claim = Callable[[sqlite3.Connection], optimized.GroupItem | None]


class Claimed(NamedTuple):
    items: list[optimized.GroupItem | None]
    steps: int


def _open(paused_items: int) -> sqlite3.Connection:
    pick = random.Random(paused_items)
    connection = sqlite3.connect(":memory:", isolation_level=None)
    optimized.create_group_queue(connection)
    baseline.create_order_index(connection)
    connection.execute("BEGIN")
    connection.executemany(
        "INSERT INTO work_group VALUES (?, ?)", ((f"g{n}", int(n < 3)) for n in range(30))
    )
    groups = [f"g{pick.randrange(3)}" for _ in range(paused_items)]
    groups += [f"g{pick.randrange(30)}" for _ in range(500)]
    connection.executemany(
        "INSERT INTO work_item (group_name, payload) VALUES (?, 'do it')", ((g,) for g in groups)
    )
    connection.execute("COMMIT")
    connection.execute("ANALYZE")
    return connection


def _run(claim: Claim) -> Callable[[sqlite3.Connection], Claimed]:
    def run(connection: sqlite3.Connection) -> Claimed:
        ticks = 0

        def tick() -> int:
            nonlocal ticks
            ticks += 1
            return 0

        connection.set_progress_handler(tick, 100)
        items = [claim(connection) for _ in range(CLAIMS)]
        connection.set_progress_handler(None, 0)
        connection.execute("UPDATE work_item SET state = 'waiting' WHERE state = 'running'")
        return Claimed(items, ticks * 100)

    return run


SUITE = Suite(
    technique="database.skip_paused_groups",
    variants=(
        Variant("walk by age", _run(baseline.claim_by_age), _open, sqlite3.Connection.close),
        Variant("groups first", _run(optimized.claim_next_active), _open, sqlite3.Connection.close),
    ),
    datasets={"small": lambda: 1_000, "medium": lambda: 10_000, "large": lambda: 60_000},
    equivalent=lambda a, b: a.items == b.items,
    observe=lambda claimed: {"vm_steps": claimed.steps},
    notes=f"{CLAIMS} claims behind the items of 3 paused groups out of 30; every run also puts the"
    " items back, which costs both the same",
)
