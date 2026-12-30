"""Indexes that cost every write and serve no query.

The server counts how often each index was used, but not since when, and a zero has several
innocent reasons: the index is new, the counters were reset, or the index is there to keep values
unique. So the counters are read twice, with a stated time between, and an index is called unused
only if nothing speaks against it. Dropping one starts by handing out the way back.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, LiteralString

import psycopg
from psycopg.pq import TransactionStatus

# Resetting a counter of this database moves the first time. A crash of the server, after which
# all counters start again, moves the second.
_CLOCK = """
SELECT extract(epoch FROM clock_timestamp())::float8,
       (SELECT concat(extract(epoch FROM stats_reset)) FROM pg_stat_database
        WHERE datname = current_database())
       || '/' || (SELECT concat(extract(epoch FROM stats_reset)) FROM pg_stat_archiver)"""

# Every index that has pages of its own, and the partitioned index at the top it is a part of.
_COUNTERS = """
SELECT s.indexrelid::text, coalesce(pg_partition_root(s.indexrelid), s.indexrelid)::oid::text,
       coalesce(s.idx_scan, 0), i.indisunique OR i.indisexclusion OR i.indisreplident
       OR i.indisclustered OR EXISTS (SELECT 1 FROM pg_constraint k WHERE k.conindid = i.indexrelid)
       OR EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                  AND d.objid = i.indexrelid AND d.deptype = 'e')
FROM pg_stat_user_indexes s JOIN pg_index i ON i.indexrelid = s.indexrelid"""

_DETAILS = """
SELECT c.oid::text, format('%%I.%%I', n.nspname, c.relname), format('%%I', c.relname),
       format('%%I.%%I', n.nspname, t.relname), c.relkind = 'I', i.indisvalid,
       CASE WHEN c.relkind = 'I'
            THEN (SELECT sum(pg_relation_size(relid)) FROM pg_partition_tree(c.oid) WHERE isleaf)
            ELSE pg_relation_size(c.oid) END::bigint AS bytes,
       (SELECT min(k.conname) FROM pg_constraint k
        WHERE k.contype = 'f' AND k.conrelid = i.indrelid
          AND (i.indkey::int2[])[0:cardinality(k.conkey) - 1] @> k.conkey),
       pg_get_indexdef(c.oid),
       (SELECT quote_ident(spcname) FROM pg_tablespace WHERE oid = c.reltablespace),
       ARRAY(SELECT format('ALTER INDEX %%I.%%I ALTER COLUMN %%s SET STATISTICS %%s',
                           n.nspname, c.relname, a.attnum, a.attstattarget)
             FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attstattarget >= 0
             ORDER BY a.attnum),
       quote_literal(obj_description(c.oid, 'pg_class'))
FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid JOIN pg_class t ON t.oid = i.indrelid
     JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.oid = ANY(%s::oid[]) ORDER BY bytes DESC, 2"""


class NoVerdict(RuntimeError):
    """The counters cannot tell which indexes are unused. The text says why."""


class StillUsed(RuntimeError):
    """The index was used, changed or replaced since it was found."""


@dataclass(frozen=True)
class IndexUsage:
    """The counters at one moment.

    All fields are plain: ``json.dumps(asdict(usage))`` and ``IndexUsage(**json.loads(text))``
    keep it for the days between the two looks.
    """

    taken_at: float
    epoch: str
    scans: Mapping[str, int]


@dataclass(frozen=True)
class UnusedIndex:
    """An index without a single use, and the statements that would bring it back.

    If ``foreign_key`` names a constraint, the index also serves deletes in the table that this
    constraint points to. Without one in the time that was watched, it looks unused.
    """

    oid: str
    name: str
    table: str
    bytes: int
    partitioned: bool
    foreign_key: str | None
    restore: tuple[str, ...]
    scans: int


@dataclass(frozen=True)
class IndexFindings:
    """The unused indexes, largest first, and the names of those too new to judge."""

    unused: list[UnusedIndex]
    unknown: list[str]


@dataclass
class _Counted:
    """The counters of an index. The parts of a partitioned one are taken together."""

    scans: int = 0
    needed: bool = False
    known: bool = False
    used: bool = False


def _count(connection: psycopg.Connection[Any], before: Mapping[str, int]) -> dict[str, _Counted]:
    counted: dict[str, _Counted] = {}
    for part, whole, scans, needed in connection.execute(_COUNTERS).fetchall():
        index = counted.setdefault(whole, _Counted())
        index.scans += scans
        index.needed |= needed
        index.known |= part in before
        index.used |= scans != before.get(part, 0)
    return counted


def _details(
    connection: psycopg.Connection[Any], counted: Mapping[str, _Counted]
) -> list[UnusedIndex]:
    found = []
    for row in connection.execute(_DETAILS, (list(counted),)).fetchall():
        oid, name, short, table, partitioned, valid, size, foreign_key = row[:8]
        definition, tablespace, statistics, comment = row[8:]
        if not valid:  # it serves no query because it cannot, which is another problem
            continue
        head = f"CREATE INDEX {short} ON {'ONLY ' if partitioned else ''}{table}"
        concurrently = "" if partitioned else "CONCURRENTLY "
        restore = [f"CREATE INDEX {concurrently}{short} ON {table}{definition[len(head) :]}"]
        if tablespace:
            restore.insert(0, f"SET default_tablespace = {tablespace}")
            restore.append("RESET default_tablespace")
        restore += statistics
        if comment:
            restore.append(f"COMMENT ON INDEX {name} IS {comment}")
        scans = counted[oid].scans
        found.append(
            UnusedIndex(oid, name, table, size, partitioned, foreign_key, tuple(restore), scans)
        )
    return found


def read_usage(connection: psycopg.Connection[Any]) -> IndexUsage:
    """Read all counters of this database, to be given to :func:`find_unused` some weeks later."""
    now, epoch = connection.execute(_CLOCK).fetchall()[0]
    counters = connection.execute(_COUNTERS).fetchall()
    return IndexUsage(now, epoch, {row[0]: row[2] for row in counters})


def find_unused(
    connection: psycopg.Connection[Any],
    since: IndexUsage,
    *,
    shortest_window: timedelta = timedelta(days=30),
) -> IndexFindings:
    """The indexes that were not used between ``since`` and now.

    Never among them: indexes that keep values unique or belong to a constraint, those that name
    rows for replication or for ``CLUSTER``, those of an extension, and invalid ones. A
    partitioned index is judged as a whole, by the use of all its parts.

    Raises :class:`NoVerdict` when less than ``shortest_window`` has passed, and when counters of
    the database were reset in between, by a command or by a crash. Only this server is asked: an
    index may serve queries on a standby.
    """
    now, epoch = connection.execute(_CLOCK).fetchall()[0]
    passed = timedelta(seconds=now - since.taken_at)
    if epoch != since.epoch:
        raise NoVerdict("the counters were reset since the first look; begin again with a new one")
    if passed < shortest_window:
        raise NoVerdict(f"only {passed} have passed of the {shortest_window} asked for")
    counted = _count(connection, since.scans)
    idle = {oid: one for oid, one in counted.items() if not (one.needed or one.used)}
    found = _details(connection, idle)
    return IndexFindings(
        [index for index in found if counted[index.oid].known],
        sorted(index.name for index in found if not counted[index.oid].known),
    )


def drop_with_restore(
    connection: psycopg.Connection[Any],
    index: UnusedIndex,
    *,
    keep: Callable[[str], object] | None = None,
    lock_seconds: float = 3.0,
) -> str:
    """Drop ``index`` and return the statement for it. Without ``keep``, only return it.

    ``keep`` is called before the drop with a script that creates the index again; what it raises
    stops the drop. Print it, or write it to a file: once the index is gone, nothing on the server
    knows how it was made.

    The drop is ``CONCURRENTLY``: it waits until the transactions that use the table have ended,
    and nobody waits for it. The server cannot do that for a partitioned index. There, all of
    the table is locked for a moment, for which it waits at most ``lock_seconds``.

    Raises :class:`StillUsed` when the index is not what it was when it was found, and
    ``ValueError`` when the connection is not in autocommit mode or is in a transaction. If the
    drop is broken off, call this again.
    """
    if not connection.autocommit or connection.info.transaction_status != TransactionStatus.IDLE:
        raise ValueError("the connection must be in autocommit mode and outside a transaction")
    now = _count(connection, {}).get(index.oid)
    if now is None or now.needed or now.scans != index.scans:
        raise StillUsed(f"{index.name} was used or changed since it was found")
    # A drop that was broken off leaves an invalid index, which has no details any more.
    for current in _details(connection, {index.oid: now}):
        if (current.name, current.restore) != (index.name, index.restore):
            raise StillUsed(f"{index.name} is another index now")
    concurrently: LiteralString = "" if index.partitioned else "CONCURRENTLY "
    statement = f"DROP INDEX {concurrently}{index.name}"
    if keep is None:
        return statement
    keep("".join(f"{line};\n" for line in index.restore))
    if index.partitioned:
        with connection.transaction():
            connection.execute(
                "SELECT set_config('lock_timeout', %s, true)", (f"{int(lock_seconds * 1000)}ms",)
            )
            connection.execute(statement.encode())
    else:
        connection.execute(statement.encode())
    return statement
