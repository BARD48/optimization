import sqlite3
from contextlib import closing

import pytest

from velopt.database.foreign_key_index import (
    MissingIndex,
    ensure_reference_indexes,
    missing_reference_indexes,
)
from velopt.database.foreign_key_index.baseline import delete_parents


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("PRAGMA foreign_keys = ON")
        opened.executescript("""
            CREATE TABLE parents (id INTEGER PRIMARY KEY, a, b, UNIQUE (a, b));
        """)
        yield opened


ONE = "CREATE TABLE c (id INTEGER PRIMARY KEY, x, p INTEGER REFERENCES parents (id));"
TWO = "CREATE TABLE c (id INTEGER, x, y, z, FOREIGN KEY (x, y) REFERENCES parents (a, b));"


@pytest.mark.parametrize(
    ("schema", "missing"),
    [
        ("CREATE TABLE c (id INTEGER PRIMARY KEY, p INTEGER);", []),
        (ONE, [("p",)]),
        (ONE + "CREATE INDEX i ON c (p);", []),
        (ONE + "CREATE INDEX i ON c (P DESC, x);", []),
        (ONE + "CREATE INDEX i ON c (x, p);", [("p",)]),
        (ONE + "CREATE INDEX i ON c (p) WHERE x = 1;", [("p",)]),
        (ONE + "CREATE INDEX i ON c (abs(p));", [("p",)]),
        ("CREATE TABLE c (p INTEGER UNIQUE REFERENCES parents);", []),
        ("CREATE TABLE c (p INTEGER PRIMARY KEY REFERENCES parents);", []),
        ("CREATE TABLE c (p TEXT PRIMARY KEY REFERENCES parents);", []),
        ("CREATE TABLE c (x, p REFERENCES parents, PRIMARY KEY (p, x)) WITHOUT ROWID;", []),
        ("CREATE TABLE c (x, p REFERENCES parents, PRIMARY KEY (x, p)) WITHOUT ROWID;", [("p",)]),
        (TWO, [("x", "y")]),
        (TWO + "CREATE INDEX i ON c (x, y);", []),
        (TWO + "CREATE INDEX i ON c (y, x, z);", []),
        (TWO + "CREATE INDEX i ON c (x);", [("x", "y")]),
        (TWO + "CREATE INDEX i ON c (x, z, y);", [("x", "y")]),
    ],
)
def test_what_is_reported(connection, schema, missing):
    connection.executescript(schema)
    assert [gap.columns for gap in missing_reference_indexes(connection)] == missing
    assert len(ensure_reference_indexes(connection)) == len(missing)
    assert missing_reference_indexes(connection) == []
    assert ensure_reference_indexes(connection) == []


def test_several_tables_and_keys_and_odd_names(connection):
    connection.executescript("""
        CREATE TABLE "my ""table" (id INTEGER PRIMARY KEY, "a b" REFERENCES parents,
            other REFERENCES parents, FOREIGN KEY ("a b") REFERENCES parents (id));
        CREATE TABLE tree (id INTEGER PRIMARY KEY, up REFERENCES tree);
        CREATE TABLE tree_up_fk (x);
    """)
    gaps = missing_reference_indexes(connection)
    assert sorted((gap.table, gap.columns) for gap in gaps) == [
        ('my "table', ("a b",)),
        ('my "table', ("other",)),
        ("tree", ("up",)),
    ]
    assert MissingIndex("tree", ("up",), "tree") in gaps
    names = ensure_reference_indexes(connection)
    assert sorted(names) == ['my "table_a b_fk', 'my "table_other_fk', "tree_up_fk2"]
    assert missing_reference_indexes(connection) == []


def plan(connection, sql):
    return " / ".join(row[-1] for row in connection.execute(f"EXPLAIN QUERY PLAN {sql}"))


@pytest.mark.parametrize(
    ("schema", "lookup"),
    [(ONE, "SELECT 1 FROM c WHERE p = 1"), (TWO, "SELECT 1 FROM c WHERE x = 1 AND y = 2")],
)
def test_the_lookup_of_children_uses_the_new_index(connection, schema, lookup):
    connection.executescript(schema)
    assert "SCAN c" in plan(connection, lookup)
    [name] = ensure_reference_indexes(connection)
    assert "SEARCH c" in plan(connection, lookup) and name in plan(connection, lookup)


@pytest.mark.parametrize("action", ["NO ACTION", "CASCADE", "SET NULL"])
def test_deletes_do_the_same_with_less_work(action):
    left, work = [], []
    for indexed in (False, True):
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("CREATE TABLE parents (id INTEGER PRIMARY KEY)")
            connection.execute(
                "CREATE TABLE c (id INTEGER PRIMARY KEY, "
                f"p INTEGER REFERENCES parents ON DELETE {action})"
            )
            connection.executemany("INSERT INTO parents VALUES (?)", ((n,) for n in range(50)))
            low = 10 if action == "NO ACTION" else 0
            connection.executemany(
                "INSERT INTO c (p) VALUES (?)", ((n % (50 - low) + low,) for n in range(1000))
            )
            if indexed:
                ensure_reference_indexes(connection)
            steps = []
            connection.set_progress_handler(lambda steps=steps: steps.append(1), 1)
            assert delete_parents(connection, "parents", "id", range(10)) == 10
            connection.set_progress_handler(None, 0)
            work.append(len(steps))
            left.append(connection.execute("SELECT id, p FROM c ORDER BY id").fetchall())
    assert left[0] == left[1]
    assert work[1] * 3 < work[0]


def test_it_joins_the_callers_transaction(connection):
    connection.executescript(ONE)
    connection.execute("INSERT INTO parents (id) VALUES (1)")
    assert ensure_reference_indexes(connection) and connection.in_transaction
    connection.rollback()
    assert len(missing_reference_indexes(connection)) == 1


def test_an_empty_database(connection):
    connection.execute("DROP TABLE parents")
    assert missing_reference_indexes(connection) == [] == ensure_reference_indexes(connection)
