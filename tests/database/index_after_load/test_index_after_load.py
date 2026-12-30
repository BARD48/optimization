import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.index_after_load import NotUnique, baseline, load_then_index

SCHEMA = """
CREATE TABLE entry (id INTEGER PRIMARY KEY, name TEXT, number INTEGER, code TEXT UNIQUE);
CREATE INDEX entry_name ON entry (name COLLATE NOCASE DESC);
CREATE INDEX "odd ""name" ON entry (lower(name), number);
CREATE INDEX entry_big ON entry (number) WHERE number > 10;
CREATE UNIQUE INDEX entry_number ON entry (number);
CREATE TABLE other (id INTEGER PRIMARY KEY, name TEXT);
CREATE INDEX other_name ON other (name);
"""
COLUMNS = ["name", "number", "code"]


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.executescript(SCHEMA)
        yield opened


def rows(count, seed=1, start=0):
    pick = random.Random(seed)
    numbers = pick.sample(range(start, start + count * 3), count)
    return [(pick.choice([None, "a", "B", "ğ"]), number, f"c{number}") for number in numbers]


def schema(connection):
    query = (
        "SELECT type, name, tbl_name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_stat%'"
        " ORDER BY type, name"
    )
    return connection.execute(query).fetchall()


def content(connection):
    return connection.execute("SELECT * FROM entry ORDER BY id").fetchall()


@pytest.mark.parametrize("replace", [False, True])
@pytest.mark.parametrize("count", [0, 1, 500])
def test_rows_and_schema_are_the_same_as_with_a_load_in_place(connection, count, replace):
    with closing(sqlite3.connect(":memory:")) as usual:
        usual.executescript(SCHEMA)
        before = schema(connection)
        for number, one in enumerate((usual, connection)):
            load = load_then_index if number else baseline.load
            assert load(one, "entry", COLUMNS, rows(20)) == 20
            new = iter(rows(count, seed=2, start=1000))
            assert load(one, "entry", COLUMNS, new, replace=replace) == count
        assert content(connection) == content(usual)
        assert len(content(connection)) == count + (0 if replace else 20)
        assert schema(connection) == before == schema(usual)
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        statistics = "SELECT * FROM sqlite_stat1 ORDER BY idx"
        assert connection.execute(statistics).fetchall() == usual.execute(statistics).fetchall()
    assert not connection.in_transaction


def test_no_index_is_there_while_the_rows_come(connection):
    seen = []

    def watched():
        for row in rows(3):
            listed = connection.execute("SELECT name FROM pragma_index_list('entry')").fetchall()
            seen.append([name for (name,) in listed])
            yield row

    load_then_index(connection, "entry", COLUMNS, watched())
    assert seen == [["sqlite_autoindex_entry_1"]] * 3


def test_rows_that_break_a_unique_index_are_reported_and_leave_the_old_state(connection):
    load_then_index(connection, "entry", COLUMNS, rows(30))
    before = content(connection), schema(connection)
    taken = before[0][0][2]
    with pytest.raises(NotUnique, match=r"entry_number.*entry\.number") as caught:
        load_then_index(connection, "entry", COLUMNS, [("x", 900, "n1"), ("x", taken, "n2")])
    assert caught.value.index == "entry_number"
    assert isinstance(caught.value, sqlite3.IntegrityError)
    assert (content(connection), schema(connection)) == before
    assert not connection.in_transaction


def broken_source():
    yield ("a", 1, "x")
    raise OSError("the file ended early")


@pytest.mark.parametrize(
    ("source", "error"),
    [
        (broken_source, OSError),
        (lambda: [("a", 1, "x"), ("b", 2, "x")], sqlite3.IntegrityError),
        (lambda: [("a", 1, "x"), ("b", 2)], sqlite3.ProgrammingError),
        (lambda: [("a", object(), "x")], sqlite3.Error),
    ],
)
@pytest.mark.parametrize("replace", [False, True])
def test_every_failure_leaves_the_old_state(connection, source, error, replace):
    load_then_index(connection, "entry", COLUMNS, rows(30, start=100))
    before = content(connection), schema(connection)
    with pytest.raises(error):
        load_then_index(connection, "entry", COLUMNS, source(), replace=replace)
    assert (content(connection), schema(connection)) == before
    assert not connection.in_transaction


def test_an_outer_transaction_keeps_control(connection):
    connection.execute("INSERT INTO other (name) VALUES ('mine')")
    with pytest.raises(NotUnique):
        load_then_index(connection, "entry", COLUMNS, [("a", 1, "x"), ("a", 1, "y")])
    assert connection.in_transaction
    assert load_then_index(connection, "entry", COLUMNS, rows(5)) == 5
    before = schema(connection)
    connection.rollback()
    assert content(connection) == [] and schema(connection) == before
    assert connection.execute("SELECT count(*) FROM other").fetchone() == (0,)


def test_readers_see_the_old_table_until_the_end(tmp_path):
    path = tmp_path / "entries.db"
    with closing(sqlite3.connect(path)) as writer, closing(sqlite3.connect(path)) as reader:
        writer.execute("PRAGMA journal_mode = WAL")
        writer.executescript(SCHEMA)
        load_then_index(writer, "entry", COLUMNS, rows(30))
        before = content(reader), schema(reader)
        during = []

        def watched():
            yield from rows(2000, seed=5)
            during.append((content(reader), schema(reader)))
            plan = reader.execute("EXPLAIN QUERY PLAN SELECT * FROM entry WHERE number = 1")
            during.append(plan.fetchone()[-1])

        load_then_index(writer, "entry", COLUMNS, watched(), replace=True)
        assert during[0] == before
        assert "entry_number" in during[1]
        assert len(content(reader)) == 2000 and schema(reader) == before[1]


def test_bad_descriptions_are_refused(connection):
    with pytest.raises(ValueError, match="at least one"):
        load_then_index(connection, "entry", [], [])
    with pytest.raises(ValueError, match="plain"):
        load_then_index(connection, 'entry"; --', ["name"], [])
    for table, columns in (("missing", ["name"]), ("entry", ["missing"])):
        with pytest.raises(sqlite3.OperationalError, match="missing"):
            load_then_index(connection, table, columns, [])
    assert not connection.in_transaction
