import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.skip_noop_update import baseline, update_changed

COLUMNS = ("name", "price")


@pytest.fixture(params=["", None], ids=["implicit", "autocommit"])
def connection(request):
    with closing(sqlite3.connect(":memory:", isolation_level=request.param)) as opened:
        opened.execute(
            "CREATE TABLE articles (id INTEGER PRIMARY KEY, name TEXT COLLATE NOCASE, "
            "price INTEGER CHECK (price <> 13), other DEFAULT 'kept')"
        )
        opened.execute("CREATE INDEX articles_name ON articles (name)")
        opened.execute("CREATE TABLE touched (id)")
        opened.execute(
            "CREATE TRIGGER touch AFTER UPDATE ON articles "
            "BEGIN INSERT INTO touched VALUES (NEW.id); END"
        )
        yield opened


def content(connection):
    return connection.execute("SELECT id, name, price, other FROM articles ORDER BY id").fetchall()


def touched(connection):
    return [key for (key,) in connection.execute("SELECT id FROM touched ORDER BY rowid")]


def store(connection, rows):
    connection.executemany("INSERT INTO articles (id, name, price) VALUES (?, ?, ?)", rows)
    connection.commit()


@pytest.mark.parametrize("count", [0, 1, 300])
def test_the_table_equals_the_baselines_and_the_count_is_real(connection, count):
    pick = random.Random(count)

    def some():
        return pick.choice([None, "", "pen", "Pen", "PEN ", "ş"]), pick.choice([None, 0, 1, -1])

    before = {key: some() for key in range(count)}
    incoming = [(key, *some()) for key in pick.sample(range(count * 2), count)]
    store(connection, [(key, *values) for key, values in before.items()])
    changed = update_changed(connection, "articles", "id", COLUMNS, iter(incoming))
    assert not connection.in_transaction
    mine = content(connection)
    different = [key for key, *new in incoming if key in before and before[key] != tuple(new)]
    assert changed == len(different) and touched(connection) == different

    connection.execute("DELETE FROM articles")
    store(connection, [(key, *values) for key, values in before.items()])
    written = baseline.update_changed(connection, "articles", "id", COLUMNS, incoming)
    assert content(connection) == mine and written == sum(key in before for key, *_ in incoming)


def test_null_to_value_and_back(connection):
    store(connection, [(1, None, None)])
    for new, changed in (((None, None), 0), (("a", None), 1), (("a", 5), 1), ((None, None), 1)):
        assert update_changed(connection, "articles", "id", COLUMNS, [(1, *new)]) == changed
        assert content(connection)[0][1:3] == new


def test_a_change_of_case_counts_although_the_column_ignores_it(connection):
    store(connection, [(1, "pen", 1)])
    assert update_changed(connection, "articles", "id", ["name"], [(1, "PEN")]) == 1
    assert content(connection)[0][1] == "PEN"


def test_values_are_compared_as_the_column_stores_them(connection):
    store(connection, [(1, "7", 7)])
    assert update_changed(connection, "articles", "id", COLUMNS, [(1, 7, "7")]) == 0
    assert update_changed(connection, "articles", "id", COLUMNS, [(1, 7, "x")]) == 1


def test_the_same_key_twice_ends_with_the_last_values(connection):
    store(connection, [(1, "a", 1)])
    rows = [(1, "b", 1), (1, "a", 1), (1, "a", 1)]
    assert update_changed(connection, "articles", "id", COLUMNS, rows) == 2
    assert content(connection)[0][1] == "a"


def test_an_error_takes_everything_back(connection):
    store(connection, [(1, "a", 1), (2, "b", 2)])
    before = content(connection)
    for bad in ((2, "x", 13), (2, "x")):
        with pytest.raises(sqlite3.Error):
            update_changed(connection, "articles", "id", COLUMNS, [(1, "new", 5), bad])
        assert content(connection) == before and not connection.in_transaction

    def source():
        yield 1, "new", 5
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        update_changed(connection, "articles", "id", COLUMNS, source())
    assert content(connection) == before and not connection.in_transaction


def test_inside_the_callers_transaction(connection):
    store(connection, [(1, "a", 1)])
    connection.execute("BEGIN")
    connection.execute("INSERT INTO articles (id, name) VALUES (2, 'mine')")
    with pytest.raises(sqlite3.IntegrityError):
        update_changed(connection, "articles", "id", ["price"], [(1, 5), (1, 13)])
    assert connection.in_transaction and len(content(connection)) == 2
    assert update_changed(connection, "articles", "id", ["price"], [(1, 5)]) == 1
    connection.rollback()
    assert content(connection) == [(1, "a", 1, "kept")]


def test_wrong_arguments(connection):
    for table, key, columns in (("a b", "id", ["x"]), ("t", 'i"', ["x"]), ("t", "id", ["x="])):
        with pytest.raises(ValueError, match="plain"):
            update_changed(connection, table, key, columns, [])
    with pytest.raises(ValueError, match="column"):
        update_changed(connection, "articles", "id", [], [])
    for key, column in (("missing", "price"), ("id", "missing")):
        with pytest.raises(sqlite3.OperationalError):
            update_changed(connection, "articles", key, [column], [(1, 1)])
