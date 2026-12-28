"""A cleaning rhythm for one table, and a way to see whether it was worth anything.

PostgreSQL cleans a table when the dead rows in it reach a share of all rows, a fifth by default.
For a very large table that is a very large number, and until then the dead rows take space. The
share can be set for one table. How much smaller the table would be without dead space is
answered by building it anew: a copy with the same rows and the same indexes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg import sql

DEFAULT_FACTOR = 0.2

_UPKEEP = """
SELECT coalesce(max(o.option_value::float8) FILTER
           (WHERE o.option_name = 'autovacuum_vacuum_scale_factor'),
           current_setting('autovacuum_vacuum_scale_factor')::float8),
       coalesce(max(o.option_value::int) FILTER
           (WHERE o.option_name = 'autovacuum_vacuum_threshold'),
           current_setting('autovacuum_vacuum_threshold')::int),
       coalesce(bool_or(o.option_name = 'autovacuum_vacuum_scale_factor'), false),
       greatest(max(c.reltuples), 0)::bigint, coalesce(max(s.n_dead_tup), 0)
FROM pg_class c LEFT JOIN pg_options_to_table(c.reloptions) o ON true
     LEFT JOIN pg_stat_all_tables s ON s.relid = c.oid
WHERE c.oid = %s::regclass"""


@dataclass(frozen=True)
class Upkeep:
    """When the server cleans a table: at ``due_at`` dead rows, of which there are ``dead`` now.

    ``rows`` and ``dead`` are the server's estimates. ``of_this_table`` tells whether the table has
    a factor of its own.
    """

    factor: float
    threshold: int
    of_this_table: bool
    rows: int
    dead: int

    @property
    def due_at(self) -> float:
        return self.threshold + self.factor * self.rows


@dataclass(frozen=True)
class TwinComparison:
    """The table with its indexes, and a freshly built one with the same rows, in bytes."""

    bytes: int
    twin_bytes: int

    @property
    def bloat(self) -> float:
        """What share of the table a rebuild would give back."""
        return max(0.0, 1 - self.twin_bytes / self.bytes) if self.bytes else 0.0


def upkeep_factor(
    rows: int, dead_per_hour: float, *, share: float = 0.02, shortest_minutes: float = 30.0
) -> float:
    """The factor with which a table is cleaned when ``share`` of it is dead.

    Each cleaning reads all indexes of the table, so it should not start more often than every
    ``shortest_minutes``. With many dead rows in an hour the factor becomes larger for that reason,
    but never larger than the default of the server.
    """
    if rows < 1 or dead_per_hour < 0 or not 0 < share < 1 or shortest_minutes <= 0:
        raise ValueError("rows, share and shortest_minutes must be positive, and share below 1")
    needed = dead_per_hour * shortest_minutes / 60 / rows
    return min(max(share, needed), DEFAULT_FACTOR)


def set_upkeep(connection: psycopg.Connection[Any], table: str, factor: float | None) -> Upkeep:
    """Give ``table`` a factor of its own, or with ``None`` that of the server again.

    Neither readers nor writers have to wait for this. Nothing but the time of the next cleaning
    changes. Returns what holds afterwards, read from the catalog.
    """
    if factor is not None and not 0 <= factor <= 100:
        raise ValueError("the factor must be between 0 and 100")
    name = sql.Identifier(*table.split("."))
    option = sql.SQL("autovacuum_vacuum_scale_factor")
    change = (
        sql.SQL("RESET ({})").format(option)
        if factor is None
        else sql.SQL("SET ({} = {})").format(option, sql.Literal(factor))
    )
    connection.execute(sql.SQL("ALTER TABLE {} {}").format(name, change))
    return read_upkeep(connection, table)


def read_upkeep(connection: psycopg.Connection[Any], table: str) -> Upkeep:
    """When the server is going to clean ``table``."""
    name = sql.Identifier(*table.split(".")).as_string(connection)
    return Upkeep(*connection.execute(_UPKEEP, (name,)).fetchall()[0])


def compare_with_twin(connection: psycopg.Connection[Any], table: str) -> TwinComparison:
    """Build ``table`` anew beside itself, compare the sizes, and drop the copy.

    Reads the whole table once and writes as much, so do it at a quiet time and with enough space
    on the disk. The table itself stays in use. The copy lives in a transaction, or a savepoint,
    that is rolled back.
    """
    name, twin = sql.Identifier(*table.split(".")), sql.Identifier("pg_temp", "velopt_twin")
    size = sql.SQL("SELECT pg_total_relation_size({}::regclass)")
    with connection.transaction(force_rollback=True):
        connection.execute(
            sql.SQL(
                "CREATE TEMP TABLE velopt_twin"
                " (LIKE {} INCLUDING INDEXES INCLUDING STORAGE INCLUDING COMPRESSION)"
            ).format(name)
        )
        connection.execute(sql.SQL("INSERT INTO {} SELECT * FROM {}").format(twin, name))
        # Filled row by row, the indexes have gaps. Built from the finished table, they have none.
        connection.execute(sql.SQL("REINDEX TABLE {}").format(twin))
        sizes = [
            connection.execute(size.format(sql.Literal(one.as_string(connection)))).fetchall()[0][0]
            for one in (name, twin)
        ]
    return TwinComparison(*sizes)
