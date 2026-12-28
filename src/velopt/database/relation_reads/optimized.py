"""Which tables and indexes do not fit into the memory of the server.

The hit ratio of a whole database hides the answer: ten thousand hits in a small table cover up
one large index that is read from below at every query. The server counts for each relation. Two
looks at these counters show what happened between them, and dividing the pages that were read by
the size of the relation makes a large and a small one comparable: an index that was read three
times over in an hour does not stay in memory.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import psycopg

# Resetting a counter of this database moves the first time. A crash of the server, after which
# all counters start again, moves the second.
_CLOCK = """
SELECT extract(epoch FROM clock_timestamp())::float8,
       (SELECT concat(extract(epoch FROM stats_reset)) FROM pg_stat_database
        WHERE datname = current_database())
       || '/' || (SELECT concat(extract(epoch FROM stats_reset)) FROM pg_stat_archiver),
       current_setting('block_size')::int"""

# The table that holds long values of another one, and its index, go by the name of that one.
_COUNTERS = """
WITH counted AS (
    SELECT relid AS oid, relid AS of, heap_blks_read AS missed, heap_blks_hit AS hit
    FROM pg_statio_all_tables
    UNION ALL
    SELECT indexrelid, relid, idx_blks_read, idx_blks_hit FROM pg_statio_all_indexes
)
SELECT c.oid::text,
       CASE WHEN owner.oid IS NULL THEN format('%I.%I', n.nspname, c.relname)
            ELSE format('%I.%I (long values)', m.nspname, owner.relname) END,
       CASE c.relkind WHEN 'i' THEN 'index' ELSE 'table' END,
       coalesce(missed, 0), coalesce(hit, 0),
       coalesce(pg_relation_size(c.oid), 0) / current_setting('block_size')::int
FROM counted JOIN pg_class c ON c.oid = counted.oid JOIN pg_namespace n ON n.oid = c.relnamespace
     LEFT JOIN pg_class owner ON owner.reltoastrelid = counted.of
     LEFT JOIN pg_namespace m ON m.oid = owner.relnamespace
WHERE coalesce(m.nspname, n.nspname) NOT IN ('pg_catalog', 'information_schema')"""


@dataclass(frozen=True)
class ReadCounters:
    """The counters at one moment.

    All fields are plain: ``json.dumps(asdict(counters))`` and ``ReadCounters(**json.loads(text))``
    keep it between the two looks.
    """

    taken_at: float
    epoch: str
    relations: Mapping[str, Sequence[Any]]


@dataclass(frozen=True)
class RelationReads:
    """What one table or index read between the two looks.

    ``read`` and ``hit`` are bytes: read from below the server's memory, and found in it. A page
    counts every time. ``times_read`` is ``read`` as a multiple of the size.
    """

    name: str
    kind: Literal["table", "index"]
    bytes: int
    read: int
    hit: int

    @property
    def times_read(self) -> float:
        return self.read / self.bytes

    @property
    def from_memory(self) -> float:
        """The share of page visits that found the page in memory."""
        return self.hit / (self.hit + self.read)


@dataclass(frozen=True)
class ReadReport:
    """Relations that were used, the one that read most first.

    ``unknown`` are those for which the counters say nothing: they are new, or the counters were
    reset. ``gone`` were dropped in between, and what they read is not known either.
    """

    seconds: float
    relations: list[RelationReads]
    unknown: list[str]
    gone: list[str]


def read_counters(connection: psycopg.Connection[Any]) -> ReadCounters:
    """Look at the counters of all relations of this database, except those of the server itself."""
    now, epoch, _ = connection.execute(_CLOCK).fetchall()[0]
    rows = connection.execute(_COUNTERS).fetchall()
    return ReadCounters(now, epoch, {row[0]: list(row[1:]) for row in rows})


def read_shares(connection: psycopg.Connection[Any], since: ReadCounters) -> ReadReport:
    """What each table and index read since ``since``.

    A relation that shrank in the meantime is measured by its larger size, so that emptying a
    table does not make it look busy. Run it outside of a transaction: within one, the server
    may show the same counters twice.
    """
    current = read_counters(connection)
    page = connection.execute(_CLOCK).fetchall()[0][2]
    relations, unknown = [], []
    for oid, (name, kind, missed, hit, pages) in current.relations.items():
        before = since.relations.get(oid)
        if current.epoch != since.epoch or before is None or missed < before[2] or hit < before[3]:
            unknown.append(name)
            continue
        read, found = missed - before[2], hit - before[3]
        if read or found:
            size = max(pages, before[4], 1) * page
            relations.append(RelationReads(name, kind, size, read * page, found * page))
    relations.sort(key=lambda one: (-one.read, -one.hit, one.name))
    gone = [row[0] for oid, row in since.relations.items() if oid not in current.relations]
    return ReadReport(current.taken_at - since.taken_at, relations, sorted(unknown), sorted(gone))
