import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.reproducible_cap import NoUniqueKey, baseline, stable_limit

QUESTION = {"order": ["-score"], "columns": ["id"], "where": "team = :t", "parameters": {"t": 1}}


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute(
            "CREATE TABLE player (id INTEGER PRIMARY KEY, team INTEGER, score INTEGER, name TEXT)"
        )
        yield opened


def fill(connection, count=600, seed=1):
    pick = random.Random(seed)
    rows = [(n, n % 3, pick.choice([None, 1, 2, 3]), f"n{n}") for n in range(1, count + 1)]
    pick.shuffle(rows)
    connection.executemany("INSERT INTO player VALUES (?, ?, ?, ?)", rows)
    return rows


def plan(connection):
    query = "EXPLAIN QUERY PLAN SELECT id FROM player WHERE team = 1 ORDER BY score DESC LIMIT 9"
    return " / ".join(row[-1] for row in connection.execute(query))


def test_another_plan_gives_the_same_rows(connection):
    rows = fill(connection)
    expected = sorted(
        (row for row in rows if row[1] == 1), key=lambda r: (r[2] or 0, r[0]), reverse=True
    )
    plans, stable, plain = set(), set(), set()
    for change in (
        "CREATE INDEX first ON player (team, score)",
        "DROP INDEX first",
        "CREATE INDEX second ON player (score, name)",
        "ANALYZE",
        "DROP INDEX second",
        "CREATE INDEX third ON player (team, name)",
    ):
        connection.execute(change)
        plans.add(plan(connection))
        stable.add(tuple(n for (n,) in stable_limit(connection, "player", 9, **QUESTION)))
        plain.add(tuple(n for (n,) in baseline.plain_limit(connection, "player", 9, **QUESTION)))
    assert len(plans) >= 3
    assert stable == {tuple(row[0] for row in expected[:9])}
    assert len(plain) > 1  # the problem this solves


def test_unrelated_changes_do_not_matter(connection):
    fill(connection)
    before = stable_limit(connection, "player", 9, **QUESTION)
    connection.execute("DELETE FROM player WHERE team = 2")
    connection.execute("INSERT INTO player (team, score) SELECT 0, 3 FROM player")
    connection.execute("CREATE TABLE other AS SELECT * FROM player")
    connection.commit()
    connection.execute("VACUUM")
    assert stable_limit(connection, "player", 9, **QUESTION) == before
    assert stable_limit(connection, "player", 9, **QUESTION) == before


def test_the_order_in_which_rows_were_stored_does_not_matter():
    answers = set()
    for seed in range(4):
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute("CREATE TABLE item (code TEXT NOT NULL UNIQUE, kind INTEGER)")
            rows = [(f"c{n:03}", n % 2) for n in range(100)]
            random.Random(seed).shuffle(rows)
            connection.executemany("INSERT INTO item VALUES (?, ?)", rows)
            answers.add(tuple(stable_limit(connection, "item", 7, order=["kind"])))
    assert answers == {tuple((f"c{n:03}", 0) for n in range(0, 14, 2))}


def test_an_index_on_the_order_still_delivers_it_without_a_sort(connection):
    fill(connection)
    connection.execute("CREATE INDEX first ON player (team, score)")
    seen = []
    connection.set_trace_callback(seen.append)
    stable_limit(connection, "player", 9, **QUESTION)
    connection.set_trace_callback(None)
    steps = [row[-1] for row in connection.execute(f"EXPLAIN QUERY PLAN {seen[-1]}")]
    assert len(steps) == 1 and "INDEX first" in steps[0]


def test_limits_and_orders(connection):
    assert stable_limit(connection, "player", 5) == []
    rows = fill(connection, 30)
    in_order = sorted(rows)
    assert stable_limit(connection, "player", 0) == []
    assert stable_limit(connection, "player", 1) == in_order[:1]
    assert stable_limit(connection, "player", 99) == in_order
    by_key = stable_limit(connection, "player", 99, order=["-id"])
    assert by_key == in_order[::-1]
    mixed = stable_limit(connection, "player", 99, order=["team", "-score"])
    assert mixed == sorted(rows, key=lambda r: (r[1], -(r[2] or 0), -r[0]))


@pytest.mark.parametrize(
    ("columns", "key"),
    [
        ("a INTEGER PRIMARY KEY, b TEXT", ["a"]),
        ("a TEXT NOT NULL, b TEXT NOT NULL, PRIMARY KEY (b, a)", ["b", "a"]),
        ("a TEXT NOT NULL UNIQUE, b TEXT", ["a"]),
        ("a TEXT PRIMARY KEY, b TEXT NOT NULL UNIQUE", ["b"]),
        ("a TEXT PRIMARY KEY, b TEXT", None),
        ("a TEXT UNIQUE, b TEXT", None),
        ("a TEXT, b TEXT", None),
        ("a INT PRIMARY KEY, b TEXT", None),
    ],
)
def test_the_key(connection, columns, key):
    connection.execute(f"CREATE TABLE t ({columns})")
    seen = []
    connection.set_trace_callback(seen.append)
    if key is None:
        with pytest.raises(NoUniqueKey, match="t has no"):
            stable_limit(connection, "t", 1)
        return
    stable_limit(connection, "t", 1)
    assert "ORDER BY " + ", ".join(f'"t"."{name}"' for name in key) + " LIMIT 1" in seen[-1]


def test_a_table_without_rowid_and_indexes_that_do_not_count(connection):
    connection.execute("CREATE TABLE w (a TEXT PRIMARY KEY, b TEXT) WITHOUT ROWID")
    connection.execute("INSERT INTO w VALUES ('x', 'y')")
    assert stable_limit(connection, "w", 3, order=["b"]) == [("x", "y")]
    connection.execute("CREATE TABLE p (a TEXT NOT NULL, b TEXT NOT NULL)")
    connection.execute("CREATE UNIQUE INDEX p_part ON p (a) WHERE b = 'x'")
    connection.execute("CREATE UNIQUE INDEX p_expression ON p (lower(a))")
    with pytest.raises(NoUniqueKey):
        stable_limit(connection, "p", 1)


def test_bad_arguments(connection):
    for arguments in ({"order": ['id"; --']}, {"columns": ["1 = 1"]}, {"order": ["-"]}):
        with pytest.raises(ValueError, match="plain"):
            stable_limit(connection, "player", 1, **arguments)
    with pytest.raises(ValueError, match="negative"):
        stable_limit(connection, "player", -1)
    with pytest.raises(sqlite3.OperationalError):
        stable_limit(connection, "player", 1, order=["missing"])
    with pytest.raises(NoUniqueKey):
        stable_limit(connection, "missing", 1)
