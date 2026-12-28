"""Eight processes look every minute whether the totals are up to date; two minutes bring news."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database.dirty_refresh import baseline, optimized

PROCESSES, MINUTES, NEWS_AT = 8, 10, (0, 6)

Refresh = Callable[[Callable[[], object]], bool]


class Refreshed(NamedTuple):
    totals: list[Any]
    refreshes: int


def _open(count: int) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:", isolation_level=None)
    connection.execute("CREATE TABLE sales (shop INTEGER, amount INTEGER)")
    connection.executemany("INSERT INTO sales VALUES (?, ?)", ((n % 50, n) for n in range(count)))
    connection.execute("CREATE TABLE totals (shop INTEGER PRIMARY KEY, amount INTEGER)")
    return connection


def _ten_minutes(
    connection: sqlite3.Connection,
    processes: list[Refresh],
    mark: Callable[[], None],
    set_clock: Callable[[float], None],
) -> Refreshed:
    connection.execute("DELETE FROM sales WHERE shop = 99")

    def action() -> None:
        connection.execute("REPLACE INTO totals SELECT shop, sum(amount) FROM sales GROUP BY shop")

    refreshes = 0
    for minute in range(MINUTES):
        set_clock(minute * 60.0)
        if minute in NEWS_AT:
            connection.execute("BEGIN")
            connection.execute("INSERT INTO sales VALUES (99, 7)")
            mark()
            connection.execute("COMMIT")
        refreshes += sum(refresh(action) for refresh in processes)
    totals = connection.execute("SELECT shop, amount FROM totals ORDER BY shop").fetchall()
    return Refreshed(totals, refreshes)


def _every_time(connection: sqlite3.Connection) -> Refreshed:
    processes: list[Refresh] = [baseline.refresh_every_time] * PROCESSES
    return _ten_minutes(connection, processes, lambda: None, lambda now: None)


def _after_a_change(connection: sqlite3.Connection) -> Refreshed:
    time = [0.0]
    connection.execute("DROP TABLE IF EXISTS refresh_gates")
    gates = [
        optimized.RefreshGate(connection, "totals", 30, clock=lambda: time[-1])
        for _ in range(PROCESSES)
    ]
    gates[0].create()
    return _ten_minutes(connection, [gate.refresh for gate in gates], gates[0].mark, time.append)


SUITE = Suite(
    technique="database.dirty_refresh",
    variants=(
        Variant("every time", _every_time, setup=_open, teardown=sqlite3.Connection.close),
        Variant("after a change", _after_a_change, setup=_open, teardown=sqlite3.Connection.close),
    ),
    datasets={"small": lambda: 500, "medium": lambda: 4_000, "large": lambda: 20_000},
    equivalent=lambda a, b: a.totals == b.totals,
    observe=lambda result: {"refreshes": result.refreshes},
    notes="the gain is the share of rounds without a change, times the number of processes",
)
