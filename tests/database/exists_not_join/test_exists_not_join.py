import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.exists_not_join import baseline, parents_with_child

OPTIONS = {"key": "id", "foreign_key": "customer", "columns": ("name",)}


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT)")
        opened.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, customer, state)")
        yield opened


def fill(connection, parents, children, seed):
    pick = random.Random(seed)
    keys = pick.sample(range(parents * 3), parents)
    connection.executemany(
        "INSERT INTO customers VALUES (?, ?)", ((k, pick.choice(["same", None, "b"])) for k in keys)
    )
    connection.executemany(
        "INSERT INTO orders (customer, state) VALUES (?, ?)",
        (
            (pick.choice([None, -1, *keys]), pick.choice(["paid", "new", None]))
            for _ in range(children)
        ),
    )


@pytest.mark.parametrize("indexed", [False, True])
@pytest.mark.parametrize("where", ["1 = 1", "state = :state", "state IS NULL"])
@pytest.mark.parametrize(
    ("parents", "children"), [(0, 0), (0, 5), (5, 0), (1, 1), (40, 60), (9, 200)]
)
def test_the_same_parents_in_the_same_order(connection, parents, children, where, indexed):
    fill(connection, parents, children, seed=parents + children)
    if indexed:
        connection.execute("CREATE INDEX orders_customer ON orders (customer, state)")
    options = {**OPTIONS, "child_where": where}
    if ":state" in where:
        options["parameters"] = {"state": "paid"}
    rows = parents_with_child(connection, "customers", "orders", **options)
    assert rows == baseline.parents_with_child(connection, "customers", "orders", **options)
    keys = [row[0] for row in rows]
    assert keys == sorted(set(keys))


def test_it_stops_at_the_first_child(connection):
    connection.execute("INSERT INTO customers VALUES (1, 'a'), (2, 'b')")
    connection.executemany("INSERT INTO orders (customer) VALUES (?)", [(1,), (2,)] * 50)
    connection.execute("CREATE INDEX orders_customer ON orders (customer)")
    looked_at = []
    connection.create_function("look", 1, lambda key: looked_at.append(key) or 1)
    options = {**OPTIONS, "child_where": "look(id)"}
    assert len(parents_with_child(connection, "customers", "orders", **options)) == 2
    assert len(looked_at) == 2
    looked_at.clear()
    baseline.parents_with_child(connection, "customers", "orders", **options)
    assert len(looked_at) == 100


def test_the_key_alone_and_rows_of_the_connections_kind(connection):
    fill(connection, 3, 30, seed=1)
    connection.row_factory = sqlite3.Row
    rows = parents_with_child(connection, "customers", "orders", key="id", foreign_key="customer")
    assert [row.keys() for row in rows] == [["id"]] * 3


def test_wrong_names(connection):
    for change in ({"key": "id --"}, {"foreign_key": 'c"'}, {"columns": ("a b",)}):
        with pytest.raises(ValueError, match="plain"):
            parents_with_child(connection, "customers", "orders", **{**OPTIONS, **change})
    for change in ({"key": "missing"}, {"foreign_key": "missing"}, {"columns": ("missing",)}):
        with pytest.raises(sqlite3.OperationalError):
            parents_with_child(connection, "customers", "orders", **{**OPTIONS, **change})
