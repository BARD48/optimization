import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.bulk_update import Updated, baseline, update_many

SCHEMA = "CREATE TABLE item (id INTEGER PRIMARY KEY, n INTEGER, r REAL, t TEXT, b BLOB, x)"
COLUMNS = ["n", "r", "t", "b", "x"]


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute(SCHEMA)
        opened.executemany("INSERT INTO item (id) VALUES (?)", ((n,) for n in range(1000)))
        opened.commit()
        yield opened


def table(connection):
    columns = ", ".join(f"{name}, typeof({name})" for name in ("id", *COLUMNS))
    return connection.execute(f"SELECT {columns} FROM item ORDER BY id").fetchall()


def hard_rows(keys, seed=1):
    pick = random.Random(seed)
    values = [None, 0, 2**63 - 1, -(2**63), 0.1, 1e-320, float("inf"), "", "7", "7.0", "ğ\0x", True]
    values += [b"", b"\x00\xff", 1 / 3, "NULL", "it's", 12345678901234567]
    return [(key, *(pick.choice(values) for _ in COLUMNS)) for key in keys]


@pytest.mark.parametrize("rows_per_statement", [1, 7, 100, 10_000])
def test_the_table_is_the_same_as_with_single_updates(connection, rows_per_statement):
    keys = random.Random(3).sample(range(-20, 1020), 400)
    rows = hard_rows(keys)
    with closing(sqlite3.connect(":memory:")) as usual:
        connection.backup(usual)
        expected = baseline.update_each(usual, "item", "id", COLUMNS, rows)
        done = update_many(
            connection, "item", "id", COLUMNS, iter(rows), rows_per_statement=rows_per_statement
        )
        assert (done.updated, done.missing) == (expected.updated, expected.missing)
        assert done.missing == [key for key in keys if not 0 <= key < 1000]
        assert table(connection) == table(usual)
    assert not connection.in_transaction


def test_few_statements(connection):
    rows = [(n, n) for n in range(1000)]
    assert update_many(connection, "item", "id", ["n"], rows) == Updated(1000, [], 5)
    assert update_many(connection, "item", "id", ["n"], [*rows, (-1, 0)]) == Updated(1000, [-1], 7)
    assert baseline.update_each(connection, "item", "id", ["n"], rows).statements == 1000


def test_nothing_one_and_only_missing(connection):
    before = table(connection)
    assert update_many(connection, "item", "id", ["n"], []) == Updated(0, [], 0)
    assert update_many(connection, "item", "id", ["n"], [(5000, 1), (None, 2)]).missing == [
        5000,
        None,
    ]
    assert table(connection) == before
    assert update_many(connection, "item", "id", ["n"], [(5, 1)]) == Updated(1, [], 1)


def test_the_limit_on_parameters_is_respected(connection):
    connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 20)
    done = update_many(connection, "item", "id", ["n", "r", "t"], [(n, n, n, n) for n in range(12)])
    assert done == Updated(12, [], 3)


@pytest.mark.parametrize("rows_per_statement", [1, 100])
@pytest.mark.parametrize("again", [7, 7.0, "7"])
def test_a_repeated_key_is_refused_and_changes_nothing(connection, rows_per_statement, again):
    before = table(connection)
    with pytest.raises(ValueError, match=r"twice|same key"):
        update_many(
            *(connection, "item", "id", ["n"], [(7, 1), (8, 1), (again, 2)]),
            rows_per_statement=rows_per_statement,
        )
    assert table(connection) == before and not connection.in_transaction


def test_text_keys_follow_the_column(connection):
    connection.execute("CREATE TABLE tag (name TEXT COLLATE NOCASE UNIQUE, n INTEGER)")
    connection.execute("INSERT INTO tag VALUES ('Red', 0), ('5', 0)")
    connection.commit()
    assert update_many(connection, "tag", "name", ["n"], [("RED", 1), (5, 2)]) == Updated(2, [], 1)
    assert connection.execute("SELECT * FROM tag ORDER BY n").fetchall() == [("Red", 1), ("5", 2)]
    with pytest.raises(ValueError, match="same key"):
        update_many(connection, "tag", "name", ["n"], [("red", 1), ("RED", 2)])


def test_a_key_that_is_not_unique_in_the_table_is_refused(connection):
    connection.execute("CREATE TABLE twin (k INTEGER, n INTEGER)")
    connection.execute("INSERT INTO twin VALUES (1, 0), (1, 0), (2, 0)")
    connection.commit()
    with pytest.raises(ValueError, match="same key"):
        update_many(connection, "twin", "k", ["n"], [(1, 5), (2, 5)])
    assert connection.execute("SELECT sum(n) FROM twin").fetchone() == (0,)


def broken():
    yield from ((n, 1) for n in range(500))
    raise OSError("the file ended early")


@pytest.mark.parametrize(
    ("rows", "error"),
    [
        (broken, OSError),
        (lambda: [(1, 1), (2, 2, 2)], ValueError),
        (lambda: [(1, 1), (2, -5)], sqlite3.IntegrityError),
        (lambda: [(1, 1), (2, object())], sqlite3.Error),
    ],
)
def test_every_error_leaves_the_table_as_it_was(connection, rows, error):
    connection.execute("CREATE TABLE plus (id INTEGER PRIMARY KEY, n INTEGER CHECK (n >= 0))")
    connection.execute("INSERT INTO plus SELECT id, 0 FROM item")
    connection.commit()
    with pytest.raises(error):
        update_many(connection, "plus", "id", ["n"], rows(), rows_per_statement=100)
    assert connection.execute("SELECT sum(n) FROM plus").fetchone() == (0,)
    assert not connection.in_transaction


def test_an_outer_transaction_keeps_control(connection):
    connection.execute("UPDATE item SET n = 1 WHERE id = 1")
    with pytest.raises(ValueError, match="twice"):
        update_many(connection, "item", "id", ["n"], [(2, 2), (2, 3)])
    assert connection.in_transaction
    update_many(connection, "item", "id", ["n"], [(3, 3)])
    select = "SELECT id, n FROM item WHERE n IS NOT NULL ORDER BY id"
    assert connection.execute(select).fetchall() == [(1, 1), (3, 3)]
    connection.rollback()
    assert connection.execute(select).fetchall() == []


def test_bad_arguments(connection):
    for columns in ([], ["n", "n"], ["id"]):
        with pytest.raises(ValueError, match="different names"):
            update_many(connection, "item", "id", columns, [])
    with pytest.raises(ValueError, match="plain"):
        update_many(connection, "item", "id", ["n = 1 --"], [])
    with pytest.raises(ValueError, match="at least 1"):
        update_many(connection, "item", "id", ["n"], [], rows_per_statement=0)
    with pytest.raises(sqlite3.OperationalError, match="missing"):
        update_many(connection, "item", "missing", ["n"], [(1, 1)])
    with pytest.raises(sqlite3.OperationalError, match="missing"):
        update_many(connection, "item", "id", ["missing"], [(1, 1)])
