import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.small_side_first import baseline, parents_of_rare_children
from velopt.database.small_side_first.benchmark import find, open_shop

OPTIONS = {"key": "id", "foreign_key": "parent", "columns": ("name",)}


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, name)")
        opened.execute("CREATE TABLE complaints (id INTEGER PRIMARY KEY, parent, state)")
        yield opened


@pytest.mark.parametrize("where", ["1 = 1", "state = :state", "state IS NULL"])
@pytest.mark.parametrize(
    ("parents", "children"), [(0, 0), (0, 3), (3, 0), (1, 1), (200, 5), (200, 400), (5, 90)]
)
def test_the_same_parents_in_the_same_order(connection, parents, children, where):
    pick = random.Random(parents + children)
    keys = pick.sample(range(-parents, parents * 2), parents)
    connection.executemany(
        "INSERT INTO orders VALUES (?, ?)", ((k, pick.choice(["same", None])) for k in keys)
    )
    connection.executemany(
        "INSERT INTO complaints (parent, state) VALUES (?, ?)",
        (
            (pick.choice([None, 10**6, *keys]), pick.choice(["open", "done", None]))
            for _ in range(children)
        ),
    )
    options = {**OPTIONS, "child_where": where}
    if ":" in where:
        options["parameters"] = {"state": "open"}
    rows = parents_of_rare_children(connection, "orders", "complaints", **options)
    assert rows == baseline.parents_of_rare_children(connection, "orders", "complaints", **options)
    assert [row[0] for row in rows] == sorted({row[0] for row in rows})


def test_the_children_are_read_and_the_parents_are_looked_up(connection):
    statements = []
    connection.set_trace_callback(statements.append)
    parents_of_rare_children(connection, "orders", "complaints", **OPTIONS)
    connection.set_trace_callback(None)
    plan = [row[-1] for row in connection.execute(f"EXPLAIN QUERY PLAN {statements[0]}")]
    assert any(line.startswith("SCAN complaints") for line in plan)
    assert any(line.startswith("SEARCH p USING INTEGER PRIMARY KEY") for line in plan)


def work(function, orders, complaints):
    with closing(open_shop(orders, complaints)) as connection:
        return find(function, connection).steps


def test_the_work_follows_the_children_and_not_the_parents():
    few, many = (work(parents_of_rare_children, orders, 30) for orders in (500, 5000))
    assert many < few * 2
    assert many * 5 < work(baseline.parents_of_rare_children, 5000, 30)


def test_there_is_no_gain_when_children_are_everywhere():
    spread = (300, 6000)
    assert work(parents_of_rare_children, *spread) > work(
        baseline.parents_of_rare_children, *spread
    )


def test_wrong_names(connection):
    for change in ({"key": "id --"}, {"foreign_key": "a.b"}, {"columns": ("a b",)}):
        with pytest.raises(ValueError, match="plain"):
            parents_of_rare_children(connection, "orders", "complaints", **{**OPTIONS, **change})
    for change in ({"key": "missing"}, {"foreign_key": "missing"}, {"columns": ("missing",)}):
        with pytest.raises(sqlite3.OperationalError):
            parents_of_rare_children(connection, "orders", "complaints", **{**OPTIONS, **change})
