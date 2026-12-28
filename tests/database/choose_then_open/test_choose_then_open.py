import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.choose_then_open import baseline, newest_with_details

OPTIONS = {
    "key": "id",
    "item_key": "message",
    "order_by": "sent",
    "columns": ("id", "sent", "subject"),
    "detail_columns": ("body",),
}


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, sent, state, subject)")
        opened.execute("CREATE TABLE bodies (id INTEGER PRIMARY KEY, message UNIQUE, body)")
        yield opened


def fill(connection, count, seed):
    pick = random.Random(seed)
    for number in pick.sample(range(count * 3), count):
        connection.execute(
            "INSERT INTO messages VALUES (?, ?, ?, ?)",
            (number, pick.choice([None, 1, 2, 3]), pick.choice(["open", "done", None]), "s"),
        )
        if pick.random() < 0.6:
            connection.execute(
                "INSERT INTO bodies (message, body) VALUES (?, ?)",
                (number, pick.choice([None, f"body {number}"])),
            )
    connection.execute("INSERT INTO bodies (message, body) VALUES (-5, 'orphan')")


@pytest.mark.parametrize("required", [False, True])
@pytest.mark.parametrize("where", ["1 = 1", "state = :state", "state = :state OR sent IS NULL"])
@pytest.mark.parametrize(("count", "limit"), [(0, 5), (1, 1), (60, 0), (60, 7), (60, 60), (60, 99)])
def test_the_same_rows_in_the_same_order(connection, count, limit, where, required):
    fill(connection, count, seed=count + limit)
    options = {**OPTIONS, "limit": limit, "where": where, "required": required}
    if ":state" in where:
        options["parameters"] = {"state": "open"}
    rows = newest_with_details(connection, "messages", "bodies", **options)
    assert rows == baseline.newest_with_details(connection, "messages", "bodies", **options)


def test_a_missing_detail_is_none_or_leaves_room_for_the_next(connection):
    connection.executemany(
        "INSERT INTO messages VALUES (?, ?, 'open', 's')", [(1, 9), (2, 8), (3, 7)]
    )
    connection.executemany("INSERT INTO bodies VALUES (?, ?, ?)", [(1, 2, "two"), (2, 3, "three")])
    options = {**OPTIONS, "columns": ("id",), "limit": 2}
    kept = newest_with_details(connection, "messages", "bodies", **options)
    assert kept == [(1, None), (2, "two")]
    full = newest_with_details(connection, "messages", "bodies", **options, required=True)
    assert full == [(2, "two"), (3, "three")]


def test_details_are_opened_for_the_winners_only(connection):
    fill(connection, 200, seed=3)
    opened = []
    connection.create_function("seen", 1, lambda body: opened.append(1) or body)
    connection.execute("CREATE VIEW watched AS SELECT message, seen(body) AS body FROM bodies")
    newest_with_details(connection, "messages", "watched", **OPTIONS, limit=5)
    assert len(opened) <= 5
    connection.execute("DROP TABLE bodies")
    connection.execute("CREATE TABLE bodies (message INTEGER PRIMARY KEY, body)")
    steps = []
    for function in (baseline.newest_with_details, newest_with_details):
        count = []
        connection.set_progress_handler(lambda count=count: count.append(1), 1)
        function(connection, "messages", "bodies", **OPTIONS, limit=5)
        connection.set_progress_handler(None, 0)
        steps.append(len(count))
    assert steps[1] < steps[0]


def test_wrong_arguments(connection):
    with pytest.raises(ValueError, match="limit"):
        newest_with_details(connection, "messages", "bodies", **OPTIONS, limit=-1)
    for change in ({"key": "id; --"}, {"order_by": "a b"}, {"detail_columns": ['x"']}):
        with pytest.raises(ValueError, match="plain"):
            newest_with_details(connection, "messages", "bodies", **{**OPTIONS, **change}, limit=1)
    with pytest.raises(ValueError, match="column"):
        newest_with_details(connection, "messages", "bodies", **{**OPTIONS, "columns": ()}, limit=1)
    for change in ({"columns": ("missing",)}, {"order_by": "missing"}, {"key": "missing"}):
        with pytest.raises(sqlite3.OperationalError):
            newest_with_details(connection, "messages", "bodies", **{**OPTIONS, **change}, limit=1)
