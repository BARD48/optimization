import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.side_table import SideValues
from velopt.database.side_table.baseline import ColumnValues


@pytest.fixture(params=["", None], ids=["implicit", "autocommit"])
def connection(request):
    with closing(sqlite3.connect(":memory:", isolation_level=request.param)) as opened:
        opened.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT)")
        opened.execute("CREATE TABLE usual (id INTEGER PRIMARY KEY, name TEXT, seen)")
        yield opened


def side(connection, **options):
    values = SideValues(connection, "people", "id", "seen", **options)
    values.create()
    return values


@pytest.mark.parametrize("seed", range(4))
def test_the_view_shows_what_the_column_would(connection, seed):
    pick = random.Random(seed)
    mine, usual = side(connection), ColumnValues(connection, "usual", "id", "seen")
    for _ in range(60):
        step, key = pick.random(), pick.randrange(12)
        if step < 0.5:
            pairs = [
                (pick.randrange(12), pick.choice([None, 1, 2.5, "x", b"y"]))
                for _ in range(pick.randrange(5))
            ]
            assert mine.set_many(iter(pairs)) == usual.set_many(iter(pairs))
        else:
            for table in ("people", "usual"):
                if step < 0.75:
                    sql = f"INSERT INTO {table} (id, name) VALUES (?, 'n') ON CONFLICT DO NOTHING"
                elif step < 0.9:
                    sql = f"DELETE FROM {table} WHERE id = ?"
                else:
                    sql = f"UPDATE OR IGNORE {table} SET id = id + 5 WHERE id = ?"
                connection.execute(sql, (key,))
            connection.commit()
        assert not connection.in_transaction
        shown = [
            connection.execute(f"SELECT id, name, seen FROM {view} ORDER BY id").fetchall()
            for view in (mine.view, usual.view)
        ]
        assert shown[0] == shown[1]
        assert mine.get(key) == usual.get(key)


@pytest.mark.parametrize("default", [None, 0, 1.5, "it's never", b"\x00"])
def test_a_missing_value_shows_the_default_and_none_is_a_value(connection, default):
    connection.execute("INSERT INTO people (id) VALUES (1), (2), (3)")
    connection.commit()
    seen = side(connection, default=default)
    assert seen.set_many([(1, "x"), (2, None)]) == 2
    rows = connection.execute(f"SELECT seen FROM {seen.view} ORDER BY id").fetchall()
    assert [value for (value,) in rows] == ["x", None, default]
    assert [seen.get(key) for key in (1, 2, 3, 99)] == ["x", None, default, default]


def test_a_new_row_does_not_inherit_the_value_of_an_old_one(connection):
    connection.execute("INSERT INTO people (id) VALUES (1)")
    seen = side(connection)
    seen.set_many([(1, "old"), (2, "nobody")])
    connection.execute("DELETE FROM people")
    connection.execute("INSERT INTO people (id) VALUES (1), (2)")
    assert connection.execute(f"SELECT seen FROM {seen.view}").fetchall() == [(None,), (None,)]


def test_the_wide_row_is_not_written(connection):
    connection.execute("CREATE TABLE written (id)")
    connection.execute(
        "CREATE TRIGGER watch AFTER UPDATE ON people BEGIN INSERT INTO written VALUES (1); END"
    )
    connection.execute("INSERT INTO people (id) VALUES (1)")
    side(connection).set_many([(1, n) for n in range(5)])
    assert connection.execute("SELECT count(*) FROM written").fetchone() == (0,)


def test_the_view_and_the_triggers_find_the_value_by_its_key(connection):
    seen = side(connection)
    [plan] = connection.execute(
        f"EXPLAIN QUERY PLAN SELECT seen FROM {seen.view} WHERE id > 0 LIMIT -1 OFFSET 1"
    ).fetchall()[1:]
    assert plan[-1].startswith("SEARCH s USING PRIMARY KEY")
    work = []
    for count in (20, 2000):
        connection.executemany("INSERT INTO people (id) VALUES (?)", ((n,) for n in range(count)))
        seen.set_many((n, 1) for n in range(count))
        steps = []
        connection.set_progress_handler(lambda steps=steps: steps.append(1), 1)
        connection.execute("UPDATE people SET id = -1 WHERE id = 5")
        connection.execute("DELETE FROM people WHERE id = -1")
        connection.set_progress_handler(None, 0)
        work.append(len(steps))
        connection.execute("DELETE FROM people")
    assert work[1] < work[0] * 2


def test_an_error_stores_nothing(connection):
    connection.execute("INSERT INTO people (id) VALUES (1)")
    connection.commit()
    seen = side(connection)
    with pytest.raises(sqlite3.Error):
        seen.set_many([(1, "new"), (1, object())])
    assert seen.get(1) is None and not connection.in_transaction
    connection.execute("BEGIN")
    seen.set_many([(1, "new")])
    assert connection.in_transaction
    connection.rollback()
    assert seen.get(1) is None


def test_create_twice_and_new_columns_of_the_table(connection):
    connection.execute("INSERT INTO people (id) VALUES (1)")
    seen = side(connection)
    seen.set_many([(1, "x")])
    seen.create()
    connection.execute("ALTER TABLE people ADD COLUMN city DEFAULT 'Lisbon'")
    row = connection.execute(f"SELECT city, seen FROM {seen.view}").fetchone()
    assert row == ("Lisbon", "x")


def test_wrong_arguments(connection):
    for names in (("people;", "id", "seen"), ("people", "id", "a b")):
        with pytest.raises(ValueError, match="plain"):
            SideValues(connection, *names)
    for names in (("usual", "id", "seen"), ("people", "missing", "seen"), ("missing", "id", "x")):
        with pytest.raises(ValueError, match="must have the column"):
            SideValues(connection, *names).create()
