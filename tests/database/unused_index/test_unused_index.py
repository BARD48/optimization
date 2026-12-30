import contextlib
import json
import threading
import time
from dataclasses import asdict, replace
from datetime import timedelta

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import (  # noqa: E402
    IndexUsage,
    NoVerdict,
    StillUsed,
    drop_with_restore,
    find_unused,
    read_usage,
)
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.unused_index import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def db():
    with scratch() as place:
        yield place
        assert place.none_left()


@pytest.fixture
def connection(db):
    with db.connect() as connection:
        connection.execute("SET enable_seqscan = off")
        yield connection


def flush(connection):
    connection.execute("SELECT pg_stat_force_next_flush()")


def table(connection, *indexes):
    connection.execute("CREATE TABLE item (id integer, name text, amount integer)")
    connection.execute("INSERT INTO item SELECT n, 'n' || n, n FROM generate_series(1, 200) n")
    for index in indexes:
        connection.execute(index)


def look(connection, since, **options):
    """Only the findings in the schema of the test; others may work in this database."""
    found = find_unused(connection, since, shortest_window=timedelta(0), **options)
    schema = connection.execute("SELECT current_schema()").fetchone()[0] + "."
    return (
        {i.name.removeprefix(schema): i for i in found.unused if i.name.startswith(schema)},
        [name.removeprefix(schema) for name in found.unknown if name.startswith(schema)],
    )


def names(connection):
    query = "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema() ORDER BY 1"
    return [name for (name,) in connection.execute(query).fetchall()]


def definition(connection, name):
    row = connection.execute(
        "SELECT pg_get_indexdef(c.oid), obj_description(c.oid, 'pg_class'), reltablespace,"
        " ARRAY(SELECT attstattarget FROM pg_attribute WHERE attrelid = c.oid ORDER BY attnum)"
        " FROM pg_class c WHERE relname = %s AND relnamespace = current_schema()::regnamespace",
        (name,),
    )
    return row.fetchone()


def test_used_unused_and_new(connection):
    table(connection, "CREATE INDEX used ON item (id)", "CREATE INDEX unused ON item (amount)")
    first = IndexUsage(**json.loads(json.dumps(asdict(read_usage(connection)))))
    assert set(look(connection, first)[0]) == {"used", "unused"}
    connection.execute("SELECT * FROM item WHERE id = 5")
    connection.execute("CREATE INDEX new ON item (name)")
    flush(connection)
    unused, unknown = look(connection, first)
    assert list(unused) == ["unused"] and unknown == ["new"]
    assert unused["unused"].bytes >= 8192 and unused["unused"].foreign_key is None
    assert unused["unused"].table.endswith(".item")
    # What was used before the first look does not count.
    assert set(look(connection, read_usage(connection))[0]) == {"used", "unused", "new"}


def test_indexes_with_another_task_are_never_found(connection):
    table(
        *(connection, "ALTER TABLE item ADD PRIMARY KEY (id)"),
        "ALTER TABLE item ADD CONSTRAINT one_name UNIQUE (name)",
        "CREATE UNIQUE INDEX unique_only ON item (amount)",
        "ALTER TABLE item ADD CONSTRAINT excluded EXCLUDE USING hash (name WITH =)",
        "ALTER TABLE item ALTER id SET NOT NULL, ALTER amount SET NOT NULL",
        "CREATE UNIQUE INDEX identity ON item (id, amount)",
        "ALTER TABLE item REPLICA IDENTITY USING INDEX identity",
        "CREATE INDEX in_order ON item (amount, id)",
        "ALTER TABLE item CLUSTER ON in_order",
        "CREATE INDEX plain ON item (amount)",
    )
    connection.execute("INSERT INTO item VALUES (201, 'x', 201)")
    with contextlib.suppress(psycopg.errors.DivisionByZero):
        connection.execute("CREATE INDEX CONCURRENTLY broken ON item ((1 / (id - 201)))")
    assert "broken" in names(connection) and len(names(connection)) == 8
    unused, unknown = look(connection, read_usage(connection))
    assert (list(unused), unknown) == (["plain"], [])
    schema = connection.execute("SELECT current_schema()").fetchone()[0]
    assert f"{schema}.one_name" in baseline.never_scanned(connection)


def test_too_short_a_window_is_no_verdict(connection):
    first = read_usage(connection)
    with pytest.raises(NoVerdict, match="have passed"):
        find_unused(connection, first)
    old = replace(first, taken_at=first.taken_at - 31 * 86400)
    assert find_unused(connection, old).unused is not None


def test_a_reset_is_no_verdict(db):
    # A database of its own, because the time of the reset belongs to all of it.
    db.admin.execute(f'CREATE DATABASE "{db.name}"')
    try:
        with psycopg.connect(db.dsn, dbname=db.name, options="", autocommit=True) as connection:
            connection.execute("CREATE TABLE item (id integer)")
            connection.execute("CREATE INDEX by_id ON item (id)")
            for reset in (
                "SELECT pg_stat_reset_single_table_counters('by_id'::regclass)",
                "SELECT pg_stat_reset()",
            ):
                first = read_usage(connection)
                find_unused(connection, first, shortest_window=timedelta(0))
                connection.execute(reset)
                with pytest.raises(NoVerdict, match="reset"):
                    find_unused(connection, first, shortest_window=timedelta(0))
    finally:
        db.admin.execute(f'DROP DATABASE "{db.name}" WITH (FORCE)')


def partitions(connection):
    connection.execute("CREATE TABLE part (id integer, amount integer) PARTITION BY RANGE (id)")
    for n in range(3):
        connection.execute(
            f"CREATE TABLE part{n} PARTITION OF part FOR VALUES FROM ({n * 100}) TO ({n + 1}00)"
        )
    connection.execute("INSERT INTO part SELECT n, n FROM generate_series(0, 299) n")
    connection.execute("CREATE INDEX whole_id ON part (id)")
    connection.execute("CREATE INDEX whole_amount ON part (amount DESC)")


def test_a_partitioned_index_is_judged_as_a_whole(connection):
    partitions(connection)
    first = read_usage(connection)
    connection.execute("SELECT * FROM part WHERE id = 150")  # one partition is enough
    connection.execute("CREATE TABLE part3 PARTITION OF part FOR VALUES FROM (300) TO (400)")
    flush(connection)
    unused, unknown = look(connection, first)
    assert (list(unused), unknown) == (["whole_amount"], [])
    index = unused["whole_amount"]
    assert index.partitioned and index.bytes >= 3 * 8192

    kept = []
    statement = drop_with_restore(connection, index, keep=kept.append)
    assert statement == f"DROP INDEX {index.name}"
    assert not [name for name in names(connection) if "amount" in name]
    for line in index.restore:
        connection.execute(line)
    assert len([name for name in names(connection) if "amount" in name]) == 5
    assert connection.execute(
        "SELECT indisvalid FROM pg_index WHERE indexrelid = 'whole_amount'::regclass"
    ).fetchone() == (True,)


def test_the_lock_for_a_partitioned_index_is_not_waited_for_long(db, connection):
    partitions(connection)
    index = look(connection, read_usage(connection))[0]["whole_amount"]
    with db.connect() as other, other.transaction():
        other.execute("SELECT count(*) FROM part")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            drop_with_restore(connection, index, keep=len, lock_seconds=0.02)
    assert "whole_amount" in names(connection)
    assert connection.execute("SHOW lock_timeout").fetchone() == ("0",)


def test_an_index_for_a_foreign_key_is_marked(connection):
    connection.execute("CREATE TABLE parent (a integer, b integer, PRIMARY KEY (a, b))")
    connection.execute(
        "CREATE TABLE child (x integer, a integer, b integer,"
        " CONSTRAINT to_parent FOREIGN KEY (a, b) REFERENCES parent)"
    )
    for name, columns in {"whole": "b, a, x", "part": "a", "late": "x, a, b"}.items():
        connection.execute(f"CREATE INDEX {name} ON child ({columns})")
    unused, _ = look(connection, read_usage(connection))
    marks = {name: index.foreign_key for name, index in unused.items()}
    assert marks == {"whole": "to_parent", "part": None, "late": None}


UNUSUAL = {
    "plain": "CREATE INDEX plain ON item (id)",
    "partial": "CREATE INDEX partial ON item (id DESC NULLS LAST) WHERE name <> ' USING it''s'",
    "expression": "CREATE INDEX expression ON item (lower(name) text_pattern_ops, (id + 1))",
    "covering": "CREATE INDEX covering ON item (id) INCLUDE (name) WITH (fillfactor = 70)",
    "hashed": "CREATE INDEX hashed ON item USING hash (name)",
    'Odd" ON ONLY x': 'CREATE INDEX "Odd"" ON ONLY x" ON item (name COLLATE "C")',
}


@pytest.mark.parametrize("name", UNUSUAL)
def test_the_way_back_leads_to_the_same_index(connection, name):
    table(connection, UNUSUAL[name])
    quoted = '"' + name.replace('"', '""') + '"'
    connection.execute(f"COMMENT ON INDEX {quoted} IS 'it''s for the \\ report'")
    if name == "expression":
        connection.execute("ALTER INDEX expression ALTER COLUMN 2 SET STATISTICS 500")
    before = definition(connection, name)
    (index,) = look(connection, read_usage(connection))[0].values()

    kept = []
    assert drop_with_restore(connection, index).startswith("DROP INDEX CONCURRENTLY ")
    assert names(connection) == [name]  # so far it was only a question
    drop_with_restore(
        connection, index, keep=lambda script: kept.append((script, len(names(connection))))
    )
    assert names(connection) == [] and kept[0][1] == 1  # first the script, then the drop
    assert kept[0][0] == ";\n".join(index.restore) + ";\n"
    for line in index.restore:
        connection.execute(line)
    assert definition(connection, name) == before


def test_the_tablespace_is_part_of_the_way_back(db, connection):
    table(connection)
    connection.execute("SET allow_in_place_tablespaces = on")
    connection.execute(f"CREATE TABLESPACE {db.name} LOCATION ''")
    try:
        connection.execute(f"CREATE INDEX far ON item (id) TABLESPACE {db.name}")
        before = definition(connection, "far")
        (index,) = look(connection, read_usage(connection))[0].values()
        drop_with_restore(connection, index, keep=len)
        for line in index.restore:
            connection.execute(line)
        assert definition(connection, "far") == before and before[2] != 0
        assert connection.execute("SHOW default_tablespace").fetchone() == ("",)
    finally:
        connection.execute("DROP TABLE item")
        connection.execute(f"DROP TABLESPACE {db.name}")


def test_a_use_or_a_change_after_the_finding_stops_the_drop(connection):
    table(connection, "CREATE INDEX a ON item (id)", "CREATE INDEX b ON item (amount)")
    unused, _ = look(connection, read_usage(connection))
    connection.execute("SELECT * FROM item WHERE id = 5")
    flush(connection)
    with pytest.raises(StillUsed, match="used"):
        drop_with_restore(connection, unused["a"], keep=len)
    connection.execute("ALTER INDEX b RENAME TO c")
    with pytest.raises(StillUsed, match="another"):
        drop_with_restore(connection, unused["b"], keep=len)
    connection.execute("DROP INDEX c")
    with pytest.raises(StillUsed):
        drop_with_restore(connection, unused["b"], keep=len)
    assert names(connection) == ["a"]


def test_an_error_while_the_way_back_is_stored_stops_the_drop(connection):
    table(connection, "CREATE INDEX a ON item (id)")
    unused, _ = look(connection, read_usage(connection))

    def full(script):
        raise OSError("disk full")

    with pytest.raises(OSError, match="disk full"):
        drop_with_restore(connection, unused["a"], keep=full)
    assert names(connection) == ["a"]


def test_others_go_on_during_the_drop_and_one_broken_off_is_finished_later(db, connection):
    table(connection, "CREATE INDEX a ON item (id)")
    index = look(connection, read_usage(connection))[0]["a"]
    errors = []

    def drop():
        try:
            drop_with_restore(connection, index, keep=len)
        except psycopg.errors.QueryCanceled as error:
            errors.append(error)

    waiting = "SELECT wait_event_type FROM pg_stat_activity WHERE pid = %s"
    pid = connection.info.backend_pid
    with db.connect() as reader, db.connect() as writer:
        with reader.transaction():
            reader.execute("SELECT count(*) FROM item")
            thread = threading.Thread(target=drop)
            thread.start()
            limit = time.monotonic() + 10
            while writer.execute(waiting, (pid,)).fetchone() != ("Lock",):
                assert time.monotonic() < limit
            writer.execute("SET lock_timeout = '2s'")
            writer.execute("INSERT INTO item VALUES (0, 'during', 0)")
            assert writer.execute("SELECT id FROM item WHERE id = 0").fetchall() == [(0,)]
            writer.execute("SELECT pg_cancel_backend(%s)", (pid,))
            thread.join(10)
        assert len(errors) == 1 and names(connection) == ["a"]
        drop_with_restore(connection, index, keep=len)
        assert names(connection) == []


def test_it_needs_a_connection_outside_a_transaction(db, connection):
    table(connection, "CREATE INDEX a ON item (id)")
    index = look(connection, read_usage(connection))[0]["a"]
    with connection.transaction(), pytest.raises(ValueError, match="autocommit"):
        drop_with_restore(connection, index, keep=len)
    with db.connect(autocommit=False) as other, pytest.raises(ValueError, match="autocommit"):
        drop_with_restore(other, index)
