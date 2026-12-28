import sqlite3
import threading
from contextlib import closing

import pytest

from velopt.database.skip_applied_setup import (
    Always,
    Applied,
    SchemaDrift,
    baseline,
    ensure_schema,
)

SETUP = [
    "CREATE TABLE IF NOT EXISTS item (id INTEGER PRIMARY KEY, name TEXT CHECK (name <> ''))",
    "create index if not exists  item_name\n ON item (name)",
    "CREATE VIEW IF NOT EXISTS short AS SELECT id FROM item",
    "CREATE TRIGGER IF NOT EXISTS log AFTER INSERT ON item BEGIN SELECT 1; END",
    "INSERT OR IGNORE INTO item VALUES (1, 'default')",
]


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        yield opened


def schema(connection):
    query = (
        "SELECT type, name, sql FROM sqlite_master"
        " WHERE name NOT LIKE '%applied_setup%' ORDER BY name"
    )
    return connection.execute(query).fetchall()


def test_the_first_start_makes_the_same_as_running_everything(connection):
    with closing(sqlite3.connect(":memory:")) as usual:
        baseline.apply_all(usual, SETUP)
        assert ensure_schema(connection, SETUP) == Applied("first", 5)
        assert schema(connection) == schema(usual) and len(schema(connection)) == 4
        rows = "SELECT * FROM item"
        assert connection.execute(rows).fetchall() == usual.execute(rows).fetchall()


def test_later_starts_only_read(connection):
    ensure_schema(connection, SETUP)
    seen = []
    connection.set_trace_callback(seen.append)
    assert ensure_schema(connection, SETUP) == Applied("unchanged", 0)
    connection.set_trace_callback(None)
    assert len(seen) == 2 and all(statement.startswith("SELECT") for statement in seen)


def test_a_start_beside_a_writer_does_not_wait(tmp_path):
    path = tmp_path / "app.db"
    with (
        closing(sqlite3.connect(path)) as writer,
        closing(sqlite3.connect(path, timeout=0)) as other,
    ):
        writer.execute("PRAGMA journal_mode = WAL")
        ensure_schema(writer, SETUP)
        writer.execute("INSERT INTO item (name) VALUES ('long write')")
        assert ensure_schema(other, SETUP).reason == "unchanged"
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            baseline.apply_all(other, SETUP)
        writer.rollback()


def test_changed_statements_run_again(connection):
    ensure_schema(connection, SETUP)
    more = [*SETUP, "CREATE TABLE IF NOT EXISTS extra (x)"]
    assert ensure_schema(connection, more) == Applied("changed", 6)
    assert ensure_schema(connection, more) == Applied("unchanged", 0)
    spaced = [statement.replace(" ON ", "   ON\n") for statement in more]
    assert ensure_schema(connection, spaced).reason == "changed"  # but no drift
    assert "extra" in [name for _, name, _ in schema(connection)]


@pytest.mark.parametrize(
    "loss", ["DROP INDEX item_name", "DROP VIEW short", "DROP TRIGGER log", "DROP TABLE item"]
)
def test_a_lost_object_comes_back(connection, loss):
    ensure_schema(connection, SETUP)
    before = schema(connection)
    connection.execute(loss)
    assert ensure_schema(connection, SETUP) == Applied("missing", 5)
    assert schema(connection) == before
    assert ensure_schema(connection, SETUP).reason == "unchanged"


@pytest.mark.parametrize(
    ("change", "named"),
    [
        (["DROP INDEX item_name", "CREATE INDEX item_name ON item (id)"], "index item_name"),
        (["ALTER TABLE item ADD COLUMN more TEXT"], "table item"),
        (["DROP VIEW short", "CREATE VIEW short AS SELECT 1"], "view short"),
        (["DROP VIEW short", "CREATE TABLE short (id)"], "view short"),
    ],
)
@pytest.mark.parametrize("known", [True, False])
def test_a_different_object_is_reported_every_time(connection, change, named, known):
    (ensure_schema if known else baseline.apply_all)(connection, SETUP)
    for statement in change:
        connection.execute(statement)
    before = schema(connection)
    for _ in range(2):
        with pytest.raises(SchemaDrift, match=named) as caught:
            ensure_schema(connection, SETUP)
        assert caught.value.objects == [named]
        assert schema(connection) == before and not connection.in_transaction


def test_an_error_in_the_middle_leaves_nothing(connection):
    good_in_memory = "INSERT INTO item (id, name) VALUES (2, 'x')"
    ensure_schema(connection, SETUP)
    connection.execute("INSERT INTO item (id, name) VALUES (2, 'taken')")
    connection.commit()
    before = schema(connection)
    changed = ["CREATE TABLE IF NOT EXISTS new (x)", *SETUP, good_in_memory]
    with pytest.raises(sqlite3.IntegrityError):
        ensure_schema(connection, changed)
    with pytest.raises(sqlite3.OperationalError, match="syntax"):
        ensure_schema(connection, [*SETUP, "CREATE TABEL x (y)"])
    assert schema(connection) == before and not connection.in_transaction
    assert ensure_schema(connection, SETUP).reason == "unchanged"


def test_statements_marked_always_run_every_time(connection):
    setup = [
        Always("PRAGMA foreign_keys = ON"),
        "CREATE TABLE IF NOT EXISTS start (n)",
        Always("INSERT INTO start VALUES (1)"),
    ]
    assert [ensure_schema(connection, setup).statements for _ in range(3)] == [3, 2, 2]
    assert connection.execute("SELECT count(*) FROM start").fetchone() == (3,)
    assert connection.execute("PRAGMA foreign_keys").fetchone() == (1,)
    assert not connection.in_transaction


def test_two_setups_do_not_mix(connection):
    other = ["CREATE TABLE IF NOT EXISTS other (x)"]
    assert ensure_schema(connection, SETUP, name="a").reason == "first"
    assert ensure_schema(connection, other, name="b").reason == "first"
    assert ensure_schema(connection, SETUP, name="a").reason == "unchanged"
    assert ensure_schema(connection, other, name="b").reason == "unchanged"
    assert ensure_schema(connection, [], name="empty") == Applied("first", 0)


def test_many_starts_at_once_apply_it_once(tmp_path):
    path = tmp_path / "app.db"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
    # Not repeatable on purpose: a second run would fail.
    strict = [statement.replace("IF NOT EXISTS ", "") for statement in SETUP]
    done, errors, start = [], [], threading.Barrier(8)

    def begin():
        try:
            with closing(sqlite3.connect(path, timeout=20)) as mine:
                start.wait(10)
                done.append(ensure_schema(mine, strict))
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=begin) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert not errors
    assert sorted(one.statements for one in done) == [0] * 7 + [5]


def test_an_open_transaction_is_refused(connection):
    connection.execute("BEGIN")
    with pytest.raises(sqlite3.ProgrammingError, match="transaction"):
        ensure_schema(connection, SETUP)
    assert connection.in_transaction
