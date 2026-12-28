import json
import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.row_local_aggregation import baseline, sum_in_row
from velopt.database.row_local_aggregation.optimized import FOLDS


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE item (id INTEGER PRIMARY KEY, code TEXT UNIQUE, list TEXT)")
        yield opened


def insert(connection, *arrays):
    connection.executemany(
        "INSERT INTO item (code, list) VALUES (?, ?)",
        (
            (f"c{number}", array if array is None else json.dumps(array))
            for number, array in enumerate(arrays)
        ),
    )


def both(connection, columns, **options):
    ours = sum_in_row(connection, "item", columns, "list", **options)
    usual = baseline.sum_by_grouping(connection, "item", columns, "list", **options)
    assert sorted(ours) == sorted(usual)
    return ours


@pytest.mark.parametrize("fold", FOLDS)
@pytest.mark.parametrize("columns", [["id"], ["code"], ["code", "id"]])
def test_it_equals_the_join_on_random_arrays(connection, fold, columns):
    pick = random.Random(len(columns))
    values = [None, 0, -7, 3, 2**40, 0.1, -2.5, 1e300]
    arrays = [[pick.choice(values) for _ in range(pick.randrange(6))] for _ in range(200)]
    insert(connection, None, [], [None], *arrays)
    connection.execute("INSERT INTO item (code, list) VALUES ('json null', 'null')")
    rows = both(connection, columns, fold=fold)
    assert len(rows) == 204
    for array, row in zip(arrays, sorted(both(connection, ["id"], fold=fold))[3:], strict=False):
        present = [value for value in array if value is not None]
        if fold == "count":
            assert row[1] == len(present)
        elif fold in ("min", "max"):
            assert row[1] == (min if fold == "min" else max)(present, default=None)


def test_rows_without_elements_stay_in_the_result(connection):
    insert(connection, [], None, [None, None], [4, None, 5])
    assert both(connection, ["code"]) == [("c0", None), ("c1", None), ("c2", None), ("c3", 9)]
    counted = both(connection, ["code"], fold="count")
    assert counted == [("c0", 0), ("c1", 0), ("c2", 0), ("c3", 2)]


def test_no_row_one_row_and_a_condition(connection):
    assert both(connection, ["id"]) == []
    insert(connection, [1, 2])
    assert both(connection, ["id"]) == [(1, 3)]
    insert_more = [("x", "[5]"), ("y", "[6]")]
    connection.executemany("INSERT INTO item (code, list) VALUES (?, ?)", insert_more)
    options = {"where": "code = :code", "parameters": {"code": "y"}}
    assert both(connection, ["id"], **options) == [(3, 6)]


def test_rows_that_look_alike_are_not_merged(connection):
    connection.execute("CREATE TABLE twin (name TEXT, list TEXT)")
    connection.executemany("INSERT INTO twin VALUES ('a', ?)", [("[1]",), ("[2]",)])
    assert sum_in_row(connection, "twin", ["name"], "list") == [("a", 1), ("a", 2)]
    assert baseline.sum_by_grouping(connection, "twin", ["name"], "list") == [("a", 3)]


def test_nothing_is_sorted(connection):
    insert(connection, [1], [2])
    seen = []
    connection.set_trace_callback(seen.append)
    both(connection, ["list"])
    connection.set_trace_callback(None)
    ours, usual = (
        " ".join(row[-1] for row in connection.execute(f"EXPLAIN QUERY PLAN {query}"))
        for query in seen
    )
    assert "TEMP B-TREE" not in ours and "SUBQUERY" in ours
    assert "TEMP B-TREE" in usual


def test_damaged_json_and_bad_arguments(connection):
    connection.execute("INSERT INTO item (code, list) VALUES ('bad', '[1, ')")
    with pytest.raises(sqlite3.OperationalError, match="JSON"):
        sum_in_row(connection, "item", ["id"], "list")
    for arguments, reason in (
        ((["id"], "list) --"), "plain"),
        ((["i d"], "list"), "plain"),
        (([], "list"), "at least one"),
    ):
        with pytest.raises(ValueError, match=reason):
            sum_in_row(connection, "item", *arguments)
    with pytest.raises(ValueError, match="fold must be"):
        sum_in_row(connection, "item", ["id"], "list", fold="group_concat")
    with pytest.raises(sqlite3.OperationalError, match="missing"):
        sum_in_row(connection, "item", ["missing"], "list")
