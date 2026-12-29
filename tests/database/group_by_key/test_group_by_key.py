import random

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.group_by_key import (  # noqa: E402
    aggregated_query,
    aggregated_rows,
    baseline,
)
from velopt.database.group_by_key.example import grouping_keys  # noqa: E402

server = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


def needs_server(test):
    for mark in server:
        test = mark(test)
    return test


ARGUMENTS = {
    "key": "id",
    "child_key": "doc",
    "columns": ("id", "title", "body"),
    "aggregates": {
        "parts": ("count(c.doc)", "0"),
        "bytes": ("sum(c.bytes)", "0"),
        "last": ("max(c.bytes)", "NULL"),
        "names": ("string_agg(c.name, ',' ORDER BY c.name)", "''"),
    },
}


@pytest.fixture(scope="module")
def place():
    with scratch() as place:
        yield place


@pytest.fixture
def session(place):
    with place.connect() as connection:
        connection.execute("DROP TABLE IF EXISTS doc, part CASCADE")
        connection.execute("CREATE TABLE doc (id int, title text, body text)")
        connection.execute("CREATE TABLE part (doc int, bytes int, name text)")
        yield connection


def fill(session, seed):
    pick = random.Random(seed)
    texts = [None, "", "same", "x" * 3000]
    documents = [(n, pick.choice(texts), pick.choice(texts)) for n in range(pick.randrange(30))]
    parts = [
        (
            pick.choice([None, 999, *range(20)]),  # no parent, a missing one, or some
            pick.choice([None, 0, 5, -3]),
            pick.choice([None, "a", "b"]),
        )
        for _ in range(pick.randrange(80))
    ]
    with session.cursor() as cursor:
        cursor.executemany("INSERT INTO doc VALUES (%s, %s, %s)", documents)
        cursor.executemany("INSERT INTO part VALUES (%s, %s, %s)", parts)


@needs_server
@pytest.mark.parametrize("seed", range(8))
def test_the_same_rows_as_grouping_by_everything(session, seed):
    fill(session, seed)
    for where, params in (
        ("true", None),
        ("p.title = %(title)s", {"title": "same"}),
        ("p.id < %(limit)s OR p.body IS NULL", {"limit": 5}),
        ("false", None),
    ):
        arguments = {**ARGUMENTS, "where": where, "params": params}
        assert aggregated_rows(session, "doc", "part", **arguments) == baseline.aggregated_rows(
            session, "doc", "part", **arguments
        )


@needs_server
def test_equal_texts_under_different_keys_stay_apart(session):
    session.execute("INSERT INTO doc VALUES (1, 't', 'b'), (2, 't', 'b'), (3, NULL, NULL)")
    session.execute("INSERT INTO part VALUES (1, 4, 'n'), (2, NULL, NULL), (NULL, 9, 'z')")
    assert aggregated_rows(session, "doc", "part", **ARGUMENTS) == [
        (1, "t", "b", 1, 4, 4, "n"),
        (2, "t", "b", 1, 0, None, ""),
        (3, None, None, 0, 0, None, ""),
    ]


def keys(session, source, columns, group):
    query = (
        f"SELECT {columns}, count(c.doc) FROM {source} p"
        f" LEFT JOIN part c ON c.doc = p.id GROUP BY {group}"
    )
    return grouping_keys(session, query)


ALL = "p.id, p.title, p.body"
WIDE = ["Group Key: p.id, p.title, p.body"]


@needs_server
def test_what_the_server_narrows_by_itself(session):
    session.execute("SET enable_hashagg = off")
    assert keys(session, "doc", ALL, ALL) == WIDE
    with pytest.raises(psycopg.errors.GroupingError):
        keys(session, "doc", ALL, "p.id")
    session.execute("CREATE UNIQUE INDEX loose ON doc (id)")
    assert keys(session, "doc", ALL, ALL) == WIDE  # the column may be NULL
    session.execute("ALTER TABLE doc ADD PRIMARY KEY (id)")
    for group in (ALL, "p.id"):
        assert keys(session, "doc", ALL, group) == ["Group Key: p.id"]
    session.execute("CREATE VIEW shown AS SELECT * FROM doc")
    assert keys(session, "shown", ALL, ALL) == ["Group Key: doc.id"]
    with pytest.raises(psycopg.errors.GroupingError):
        keys(session, "shown", ALL, "p.id")
    kept = keys(session, "(SELECT * FROM doc OFFSET 0)", ALL, ALL)
    assert kept[0].count(",") == 2


@needs_server
def test_the_outer_side_of_a_join_is_narrowed_too(session):
    session.execute("ALTER TABLE doc ADD PRIMARY KEY (id)")
    query = (
        "SELECT p.id, p.title, count(*) FROM part c LEFT JOIN doc p ON c.doc = p.id"
        " GROUP BY p.id, p.title"
    )
    session.execute("SET enable_hashagg = off")
    assert grouping_keys(session, query) == ["Group Key: p.id"]


@needs_server
def test_children_first_groups_one_column_without_any_key(session):
    query = aggregated_query("doc", "part", **ARGUMENTS)
    assert grouping_keys(session, query) == ["Group Key: c.doc"]


def test_a_condition_is_used_twice_and_only_when_there_is_one():
    plain = aggregated_query("doc", "part", **ARGUMENTS)
    chosen = aggregated_query("doc", "part", where="p.live", **ARGUMENTS)
    assert " IN (SELECT" not in plain and chosen.count("p.live") == 2


@pytest.mark.parametrize(
    "change",
    [
        {"columns": ()},
        {"aggregates": {}},
        {"where": "p.id = %s"},
        {"key": "id; --"},
        {"aggregates": {'a"': ("count(*)", "0")}},
    ],
)
def test_bad_arguments_are_refused(change):
    with pytest.raises(ValueError):
        aggregated_query("doc", "part", **{**ARGUMENTS, **change})
