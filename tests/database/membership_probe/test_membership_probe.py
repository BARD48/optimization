import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.membership_probe import baseline, visible_top
from velopt.database.membership_probe.benchmark import find, open_search

COLUMNS = {"reader_column": "reader", "item_column": "item"}


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE grants (reader, item, UNIQUE (reader, item))")
        yield opened


@pytest.mark.parametrize("limit", [0, 1, 5, 1000])
@pytest.mark.parametrize("share", [0, 0.1, 0.9, 1])
def test_the_same_keys_as_with_a_set(connection, share, limit):
    pick = random.Random(limit)
    items = [*range(60), *(f"text {n}" for n in range(60))]
    for reader in ("ada", "bo"):
        connection.executemany(
            "INSERT INTO grants VALUES (?, ?)",
            ((reader, item) for item in [*items, None, 999] if pick.random() < share),
        )
    ranking = [None, *pick.choices([*items, "unknown"], k=150)]
    for reader in ("ada", "nobody", None):
        options = {**COLUMNS, "reader": reader, "limit": limit}
        found = visible_top(connection, iter(ranking), "grants", **options)
        assert found == baseline.visible_top(connection, iter(ranking), "grants", **options)


def test_no_lookup_and_no_candidate_more_than_needed(connection):
    connection.executemany("INSERT INTO grants VALUES ('ada', ?)", ((n,) for n in range(0, 100, 2)))
    taken, lookups = [], []

    def ranking():
        for key in (1, 4, 3, 8, 5, 6, 7):
            taken.append(key)
            yield key

    connection.set_trace_callback(lookups.append)
    options = {**COLUMNS, "reader": "ada"}
    assert visible_top(connection, ranking(), "grants", **options, limit=2) == [4, 8]
    assert taken == [1, 4, 3, 8] and len(lookups) == 4
    taken.clear()
    assert visible_top(connection, ranking(), "grants", **options, limit=0) == []
    assert taken == []


def test_the_lookup_uses_the_index(connection):
    statements = []
    connection.set_trace_callback(statements.append)
    visible_top(connection, [1], "grants", **COLUMNS, reader="ada", limit=1)
    connection.set_trace_callback(None)
    plan = [row[-1] for row in connection.execute(f"EXPLAIN QUERY PLAN {statements[0]}")]
    assert "(reader=? AND item=?)" in plan[0]


def steps(function, share):
    search = open_search(5000, share)
    with closing(search.connection):
        return find(function, search).steps


def test_which_side_wins_depends_on_how_much_is_visible():
    assert steps(visible_top, 0.8) * 10 < steps(baseline.visible_top, 0.8)
    assert steps(visible_top, 0.001) > steps(baseline.visible_top, 0.001)


def test_wrong_arguments_and_a_failing_ranking(connection):
    options = {**COLUMNS, "reader": "ada", "limit": 1}
    with pytest.raises(ValueError, match="limit"):
        visible_top(connection, [1], "grants", **{**options, "limit": -1})
    with pytest.raises(ValueError, match="plain"):
        visible_top(connection, [1], "grants g", **options)
    with pytest.raises(sqlite3.OperationalError):
        visible_top(connection, [1], "grants", **{**options, "item_column": "missing"})

    def ranking():
        yield 1
        raise RuntimeError("search failed")

    with pytest.raises(RuntimeError, match="search failed"):
        visible_top(connection, ranking(), "grants", **options)
