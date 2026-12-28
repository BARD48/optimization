import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.diff_write import Changes, baseline, sync_children

COLUMNS = ("code", "value")


def create():
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE lines (id INTEGER PRIMARY KEY, list INTEGER, code, "
        "value CHECK (value <> 13), place INTEGER, extra DEFAULT 'new', UNIQUE (list, code))"
    )
    return connection


@pytest.fixture
def connection():
    with closing(create()) as opened:
        yield opened


def content(connection, order="place, code"):
    return connection.execute(
        f"SELECT list, code, value, typeof(value), place FROM lines ORDER BY list, {order}"
    ).fetchall()


@pytest.mark.parametrize("order_column", [None, "place"])
@pytest.mark.parametrize("seed", range(4))
def test_any_sequence_of_lists_equals_full_replacement(seed, order_column):
    pick = random.Random(seed)
    values = [None, 0, 1, 1.0, True, "1", "", b"1", 2**60, "ş"]
    with closing(create()) as mine, closing(create()) as usual:
        for _ in range(25):
            parent = pick.choice([1, 2, 3])
            codes = pick.sample(["a", "b", "c", "d", 5, 6, "5"], pick.randint(0, 7))
            rows = [(code, pick.choice(values)) for code in codes]
            for connection, sync in ((mine, sync_children), (usual, baseline.sync_children)):
                sync(connection, "lines", "list", parent, COLUMNS, rows, order_column=order_column)
                assert not connection.in_transaction
            assert content(mine) == content(usual)


def test_only_differences_are_written(connection):
    def save(*rows):
        before = connection.total_changes
        changes = sync_children(
            connection, "lines", "list", 1, COLUMNS, iter(rows), order_column="place"
        )
        assert connection.total_changes - before == sum(changes)
        return changes

    assert save(("a", 1), ("b", None), ("c", 3)) == Changes(3, 0, 0)
    assert save(("a", 1), ("b", None), ("c", 3)) == Changes(0, 0, 0)
    assert save(("a", 1), ("b", 2), ("c", 3)) == Changes(0, 1, 0)
    assert save(("a", 1), ("b", None), ("d", 3)) == Changes(1, 1, 1)
    assert save(("b", None), ("a", 1), ("d", 3)) == Changes(0, 2, 0)
    assert save() == Changes(0, 0, 3)


def test_rows_that_stay_keep_their_id_and_their_other_columns(connection):
    sync_children(connection, "lines", "list", 1, COLUMNS, [("a", 1), ("b", 2)])
    connection.execute("UPDATE lines SET extra = 'mine'")
    connection.commit()
    sync_children(connection, "lines", "list", 1, COLUMNS, [("b", 9), ("c", 3)])
    rows = connection.execute("SELECT id, code, value, extra FROM lines ORDER BY id").fetchall()
    assert rows == [(2, "b", 9, "mine"), (3, "c", 3, "new")]


def test_the_key_can_be_the_only_column(connection):
    sync_children(connection, "lines", "list", 1, ["code"], [("a",), ("b",)])
    connection.execute("UPDATE lines SET value = 7")
    connection.commit()
    assert sync_children(connection, "lines", "list", 1, ["code"], [("b",), ("c",)]) == (1, 0, 1)
    assert [row[1:3] for row in content(connection)] == [("b", 7), ("c", None)]


@pytest.mark.parametrize("rows", [[("a", 1), ("a", 2)], [(None, 1)], [("a",)], [("a", 1, 2)]])
def test_a_bad_list_is_refused_before_anything_is_written(connection, rows):
    sync_children(connection, "lines", "list", 1, COLUMNS, [("x", 1)])
    before = connection.total_changes
    with pytest.raises(ValueError, match="row"):
        sync_children(connection, "lines", "list", 1, COLUMNS, rows)
    assert connection.total_changes == before and not connection.in_transaction


def test_a_refused_value_changes_nothing(connection):
    sync_children(connection, "lines", "list", 1, COLUMNS, [("a", 1), ("b", 2)])
    before = content(connection)
    for rows in ([("b", 3), ("c", 13)], [("b", 13)]):
        with pytest.raises(sqlite3.IntegrityError):
            sync_children(connection, "lines", "list", 1, COLUMNS, rows)
        assert content(connection) == before and not connection.in_transaction


def test_inside_the_callers_transaction(connection):
    connection.execute("INSERT INTO lines (list, code) VALUES (9, 'mine')")
    assert connection.in_transaction
    with pytest.raises(sqlite3.IntegrityError):
        sync_children(connection, "lines", "list", 1, COLUMNS, [("a", 1), ("b", 13)])
    sync_children(connection, "lines", "list", 1, COLUMNS, [("a", 1)])
    assert connection.in_transaction
    assert [row[:2] for row in content(connection)] == [(1, "a"), (9, "mine")]
    connection.rollback()
    assert content(connection) == []


def test_wrong_names(connection):
    for table, owner, columns in (("l i", "list", COLUMNS), ("lines", "li;", COLUMNS)):
        with pytest.raises(ValueError, match="plain"):
            sync_children(connection, table, owner, 1, columns, [])
    with pytest.raises(ValueError, match="columns"):
        sync_children(connection, "lines", "list", 1, [], [])
    with pytest.raises(sqlite3.OperationalError):
        sync_children(connection, "lines", "list", 1, ["code", "missing"], [("a", 1)])
    assert not connection.in_transaction
