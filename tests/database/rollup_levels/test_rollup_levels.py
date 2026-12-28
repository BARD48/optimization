import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.rollup_levels import (
    Rollup,
    baseline,
    create_rollup,
    rollup_total,
    touch_parents,
)

ROLLUP = Rollup("item", "parent", "amount", "sums")
SCHEMA = "CREATE TABLE item (id INTEGER PRIMARY KEY, parent TEXT, amount INTEGER)"


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute(SCHEMA)
        yield opened


def fill(connection, rows):
    with connection:
        connection.executemany("INSERT INTO item (parent, amount) VALUES (?, ?)", rows)


def stored(connection):
    return sorted(connection.execute("SELECT parent, items, amount FROM sums"), key=repr)


def recounted(connection):
    query = "SELECT parent, count(*), coalesce(sum(amount), 0) FROM item GROUP BY parent"
    return sorted(connection.execute(query), key=repr)


@pytest.mark.parametrize("seed", range(3))
def test_it_equals_a_recount_after_every_random_change(connection, seed):
    pick = random.Random(seed)
    parents = ["a", "b", "ğ", "", "1", None]
    fill(connection, [(pick.choice(parents), pick.choice([None, *range(9)])) for _ in range(60)])
    create_rollup(connection, ROLLUP)
    for _ in range(300):
        ids = [row[0] for row in connection.execute("SELECT id FROM item")]
        kind = pick.choice(["insert", "update", "delete", "move"]) if ids else "insert"
        new, amount = pick.choice(parents), pick.choice([None, -5, 0, 10**12])
        with connection:
            if kind == "insert":
                touched = {new}
                connection.execute("INSERT INTO item (parent, amount) VALUES (?, ?)", (new, amount))
            else:
                item = pick.choice(ids)
                select = "SELECT parent FROM item WHERE id = ?"
                touched = {connection.execute(select, (item,)).fetchone()[0]}
                if kind == "update":
                    connection.execute("UPDATE item SET amount = ? WHERE id = ?", (amount, item))
                elif kind == "delete":
                    connection.execute("DELETE FROM item WHERE id = ?", (item,))
                else:
                    touched.add(new)
                    connection.execute("UPDATE item SET parent = ? WHERE id = ?", (new, item))
            assert touch_parents(connection, ROLLUP, touched) == len(touched)
        assert stored(connection) == recounted(connection)
        assert rollup_total(connection, ROLLUP) == baseline.full_total(connection, ROLLUP)


def test_empty_and_the_last_item_of_a_parent(connection):
    create_rollup(connection, ROLLUP)
    assert rollup_total(connection, ROLLUP) == (0, 0) == baseline.full_total(connection, ROLLUP)
    with connection:
        connection.execute("INSERT INTO item (parent, amount) VALUES ('a', 3)")
        touch_parents(connection, ROLLUP, ["a", "a", "never seen"])
    assert stored(connection) == [("a", 1, 3)]
    with connection:
        connection.execute("DELETE FROM item")
        touch_parents(connection, ROLLUP, iter(["a"]))
    assert stored(connection) == []


def test_a_change_and_its_sums_are_one_transaction(connection):
    fill(connection, [("a", 1), ("b", 2)])
    create_rollup(connection, ROLLUP)
    with pytest.raises(ZeroDivisionError), connection:
        connection.execute("UPDATE item SET amount = 100")
        touch_parents(connection, ROLLUP, ["a", "b"])
        assert rollup_total(connection, ROLLUP) == (2, 200)
        raise ZeroDivisionError
    assert rollup_total(connection, ROLLUP) == (2, 3) == baseline.full_total(connection, ROLLUP)
    with pytest.raises(sqlite3.ProgrammingError, match="transaction"):
        touch_parents(connection, ROLLUP, ["a"])


def test_the_type_of_the_parent_column_decides_as_in_the_items(connection):
    connection.execute("CREATE TABLE line (id INTEGER PRIMARY KEY, parent INTEGER, amount REAL)")
    rollup = Rollup("line", "parent", "amount", "line_sums")
    connection.execute("INSERT INTO line (parent, amount) VALUES (5, 0.5)")
    connection.commit()
    create_rollup(connection, rollup)
    with connection:
        connection.execute("INSERT INTO line (parent, amount) VALUES (5, 0.25)")
        touch_parents(connection, rollup, ["5"])  # text, as it may come from a form
    assert connection.execute("SELECT * FROM line_sums").fetchall() == [(5, 2, 0.75)]


def test_making_it_anew_repairs_and_keeps_the_callers_transaction(connection):
    fill(connection, [("a", 1)])
    create_rollup(connection, ROLLUP)
    connection.execute("INSERT INTO item (parent, amount) VALUES ('b', 7)")
    create_rollup(connection, ROLLUP)
    assert connection.in_transaction
    assert rollup_total(connection, ROLLUP) == (2, 8)
    connection.rollback()
    assert rollup_total(connection, ROLLUP) == (1, 1) == baseline.full_total(connection, ROLLUP)


def test_a_failed_build_leaves_nothing(connection):
    fill(connection, [("a", 2**63 - 1), ("a", 2**63 - 1)])
    with pytest.raises(sqlite3.Error, match="overflow"):
        create_rollup(connection, ROLLUP)
    assert not connection.in_transaction
    names = [name for (name,) in connection.execute("SELECT name FROM sqlite_master")]
    assert names == ["item"]


def test_two_connections_agree(tmp_path):
    path = tmp_path / "items.db"
    with closing(sqlite3.connect(path)) as one, closing(sqlite3.connect(path)) as two:
        one.execute("PRAGMA journal_mode = WAL")
        one.execute(SCHEMA)
        fill(one, [("a", 1), ("b", 2)])
        create_rollup(one, ROLLUP)
        one.execute("INSERT INTO item (parent, amount) VALUES ('a', 10)")
        touch_parents(one, ROLLUP, ["a"])
        assert rollup_total(two, ROLLUP) == (2, 3) == baseline.full_total(two, ROLLUP)
        one.commit()
        with two:
            two.execute("INSERT INTO item (parent, amount) VALUES ('a', 100)")
            touch_parents(two, ROLLUP, ["a"])
        assert rollup_total(one, ROLLUP) == (4, 113) == baseline.full_total(one, ROLLUP)


def test_a_touch_reads_only_the_items_of_that_parent(connection):
    fill(connection, [(f"p{n % 100}", n) for n in range(20_000)])
    create_rollup(connection, ROLLUP)
    steps = {}
    for name, work in (
        ("touch", lambda: touch_parents(connection, ROLLUP, ["p7"])),
        ("recount", lambda: baseline.full_total(connection, ROLLUP)),
    ):
        ticks = []
        connection.execute("BEGIN")
        connection.set_progress_handler(lambda seen=ticks: seen.append(1), 100)
        work()
        connection.set_progress_handler(None, 0)
        connection.rollback()
        steps[name] = len(ticks)
    assert steps["touch"] * 10 < steps["recount"]


def test_bad_names_are_refused(connection):
    with pytest.raises(ValueError, match="plain"):
        create_rollup(connection, Rollup('item"; --', "parent", "amount", "sums"))
    with pytest.raises(sqlite3.OperationalError):
        create_rollup(connection, Rollup("item", "parent", "missing", "sums"))
    assert not connection.in_transaction
