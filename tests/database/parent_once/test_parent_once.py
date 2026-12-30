import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.parent_once import baseline, children_with_parents

SCHEMA = """
    CREATE TABLE documents (id INTEGER PRIMARY KEY, title, summary);
    CREATE TABLE passages (id INTEGER PRIMARY KEY, document INTEGER, place INTEGER);
"""
OPTIONS = {
    "key": "id",
    "foreign_key": "document",
    "parent_columns": ("title", "summary"),
    "child_columns": ("id", "place"),
}


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.executescript(SCHEMA)
        yield opened


def fill(connection, parents, children, seed):
    pick = random.Random(seed)
    connection.executemany(
        "INSERT INTO documents VALUES (?, ?, ?)",
        ((n, pick.choice(["same", None]), pick.choice(["text", None])) for n in range(parents)),
    )
    connection.executemany(
        "INSERT INTO passages (document, place) VALUES (?, ?)",
        (
            (pick.choice([None, -1, *range(parents)]), pick.choice([None, 1, 2]))
            for _ in range(children)
        ),
    )
    connection.commit()


@pytest.mark.parametrize("where", ["1 = 1", "place = :place", "place IS NULL"])
@pytest.mark.parametrize(("parents", "children"), [(0, 0), (0, 4), (4, 0), (1, 1), (12, 150)])
def test_the_same_pairs_in_the_same_order(connection, parents, children, where):
    fill(connection, parents, children, seed=parents + children)
    options = {**OPTIONS, "where": where, "parameters": {"place": 1} if ":" in where else None}
    pairs = children_with_parents(connection, "documents", "passages", **options)
    expected = baseline.children_with_parents(connection, "documents", "passages", **options)
    assert pairs == expected
    assert not connection.in_transaction


def test_children_share_their_parent_and_a_parent_of_nulls_is_no_orphan(connection):
    connection.execute("INSERT INTO documents VALUES (1, NULL, NULL), (2, 'two', 'x')")
    connection.executemany("INSERT INTO passages (document) VALUES (?)", [(1,), (2,), (2,), (3,)])
    pairs = children_with_parents(connection, "documents", "passages", **OPTIONS)
    parents = [parent for _, parent in pairs]
    assert parents == [(None, None), ("two", "x"), ("two", "x"), None]
    assert parents[1] is parents[2]


def test_every_parent_is_fetched_once_and_only_if_it_is_needed(connection):
    fill(connection, 50, 400, seed=2)
    fetched = []
    connection.create_function("seen", 1, lambda title: fetched.append(title) or title)
    connection.execute("CREATE VIEW watched AS SELECT id, seen(id) AS title FROM documents")
    connection.execute("DELETE FROM passages WHERE document >= 10")
    options = {**OPTIONS, "parent_columns": ("title",)}
    children_with_parents(connection, "watched", "passages", **options)
    assert sorted(fetched) == list(range(10))


def test_a_write_between_the_two_queries_is_not_seen(tmp_path):
    path = tmp_path / "library.db"
    with closing(sqlite3.connect(path)) as reader, closing(sqlite3.connect(path)) as writer:
        reader.execute("PRAGMA journal_mode = WAL")
        reader.executescript(SCHEMA)
        reader.execute("INSERT INTO documents VALUES (1, 'old', '')")
        reader.execute("INSERT INTO passages (document) VALUES (1)")
        reader.commit()
        writes = 0

        def before_each(statement):
            nonlocal writes
            if "documents" in statement:
                writes += 1
                with writer:
                    writer.execute("UPDATE documents SET title = 'new'")
                    writer.execute("DELETE FROM passages")

        reader.set_trace_callback(before_each)
        pairs = children_with_parents(reader, "documents", "passages", **OPTIONS)
        reader.set_trace_callback(None)
        assert writes == 1 and pairs == [((1, None), ("old", ""))]
        assert children_with_parents(reader, "documents", "passages", **OPTIONS) == []


def test_the_callers_transaction_stays_open(connection):
    connection.execute("INSERT INTO documents VALUES (1, 'mine', '')")
    connection.execute("INSERT INTO passages (document) VALUES (1)")
    assert connection.in_transaction
    [(_, parent)] = children_with_parents(connection, "documents", "passages", **OPTIONS)
    assert parent == ("mine", "") and connection.in_transaction


def test_errors_leave_no_transaction(connection):
    for change in ({"key": "missing"}, {"child_columns": ("missing",)}, {"where": "missing"}):
        with pytest.raises(sqlite3.OperationalError):
            children_with_parents(connection, "documents", "passages", **{**OPTIONS, **change})
        assert not connection.in_transaction
    for change in ({"key": "id;"}, {"parent_columns": ()}, {"child_columns": ()}):
        with pytest.raises(ValueError, match=r"plain|column"):
            children_with_parents(connection, "documents", "passages", **{**OPTIONS, **change})


def test_rows_are_plain_tuples_for_any_row_factory(connection):
    fill(connection, 3, 5, seed=4)
    expected = children_with_parents(connection, "documents", "passages", **OPTIONS)
    connection.row_factory = lambda cursor, row: {"n": len(row)}
    assert children_with_parents(connection, "documents", "passages", **OPTIONS) == expected
