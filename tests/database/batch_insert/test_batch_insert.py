import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.batch_insert import InsertError, baseline, insert_many


@pytest.fixture(params=["", None], ids=["implicit", "autocommit"])
def connection(request):
    with closing(sqlite3.connect(":memory:", isolation_level=request.param)) as opened:
        opened.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT NOT NULL, extra)")
        yield opened


def content(connection):
    return connection.execute("SELECT id, name, extra FROM items ORDER BY id").fetchall()


@pytest.mark.parametrize("count", [0, 1, 2, 999, 1000])
def test_the_table_equals_the_baselines(connection, count):
    pick = random.Random(count)
    values = [None, 1, 2.5, "x'; --", b"\0\xff", "ş", 2**62]
    rows = [(n, f"name {pick.random()}", pick.choice(values)) for n in range(count)]
    assert insert_many(connection, "items", ("id", "name", "extra"), iter(rows)) == count
    assert not connection.in_transaction
    assert content(connection) == rows
    connection.execute("DELETE FROM items")
    connection.commit()
    assert baseline.insert_many(connection, "items", ("id", "name", "extra"), rows) == count
    assert content(connection) == rows


def test_rows_are_read_one_at_a_time(connection):
    waiting = 0

    def source():
        nonlocal waiting
        for number in range(500):
            waiting += 1
            assert waiting == 1
            yield number, "n"
            waiting -= 1

    assert insert_many(connection, "items", ("id", "name"), source()) == 500


def test_one_commit_for_all(connection):
    statements = []
    connection.set_trace_callback(statements.append)
    insert_many(connection, "items", ("id", "name"), [(n, "n") for n in range(50)])
    assert statements.count("COMMIT") == 1
    assert sum(s.startswith("BEGIN") for s in statements) == 1


@pytest.mark.parametrize("position", [0, 3, 9])
@pytest.mark.parametrize("bad", [(4, None), (0, "taken"), (1,), (object(), "n")])
def test_the_refused_row_is_named_and_nothing_stays(connection, position, bad):
    connection.execute("INSERT INTO items VALUES (0, 'there before', NULL)")
    connection.commit()
    rows = [(n, "n") for n in range(100, 109)]
    rows.insert(position, bad)
    with pytest.raises(InsertError, match=f"row {position}: ") as caught:
        insert_many(connection, "items", ("id", "name"), rows)
    assert caught.value.row == position
    assert isinstance(caught.value.__cause__, sqlite3.Error)
    assert content(connection) == [(0, "there before", None)]
    assert not connection.in_transaction


@pytest.mark.parametrize("error", [RuntimeError("gone"), KeyboardInterrupt(), sqlite3.Error("src")])
def test_an_error_of_the_source_passes_through(connection, error):
    def source():
        yield 1, "n"
        yield 2, "n"
        raise error

    with pytest.raises(type(error)) as caught:
        insert_many(connection, "items", ("id", "name"), source())
    assert caught.value is error
    assert content(connection) == [] and not connection.in_transaction


def test_inside_the_callers_transaction(connection):
    connection.execute("BEGIN")
    connection.execute("INSERT INTO items VALUES (1, 'mine', NULL)")
    with pytest.raises(InsertError):
        insert_many(connection, "items", ("id", "name"), [(2, "n"), (1, "taken")])
    assert connection.in_transaction and content(connection) == [(1, "mine", None)]
    insert_many(connection, "items", ("id", "name"), [(2, "n"), (3, "n")])
    assert connection.in_transaction
    connection.rollback()
    assert content(connection) == []


def test_a_transaction_the_database_ended_itself(connection):
    connection.execute(
        "CREATE TRIGGER stop BEFORE INSERT ON items WHEN NEW.id = 13 "
        "BEGIN SELECT raise(ROLLBACK, 'no 13'); END"
    )
    connection.execute("BEGIN")
    with pytest.raises(InsertError, match="row 1: no 13"):
        insert_many(connection, "items", ("id", "name"), [(12, "n"), (13, "n")])
    assert not connection.in_transaction and content(connection) == []


def test_another_writer_is_reported(tmp_path):
    path = tmp_path / "items.db"
    with closing(sqlite3.connect(path)) as one, closing(sqlite3.connect(path, timeout=0)) as two:
        one.execute("CREATE TABLE items (id INTEGER PRIMARY KEY)")
        one.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            insert_many(two, "items", ("id",), [(1,)])
        one.commit()
        assert insert_many(two, "items", ("id",), [(1,)]) == 1


@pytest.mark.parametrize(
    ("table", "columns"),
    [("items; DROP TABLE items", ("id",)), ("items", ('id") --',)), ("a.items", ("id",))],
)
def test_names_that_are_not_names_are_refused(connection, table, columns):
    with pytest.raises(ValueError, match="plain"):
        insert_many(connection, table, columns, [])


def test_no_columns_and_unknown_columns(connection):
    with pytest.raises(ValueError, match="column"):
        insert_many(connection, "items", (), [()])
    with pytest.raises(sqlite3.OperationalError):
        insert_many(connection, "items", ("missing",), [(1,)])
    assert not connection.in_transaction
