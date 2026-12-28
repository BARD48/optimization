import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.split_or import baseline, either_column
from velopt.database.split_or.benchmark import find, open_mail

NAMES = ("messages", "sender", "receiver")
OPTIONS = {"key": "id", "order_by": "sent", "columns": ("sender", "receiver", "body")}
INDEXES = """
    CREATE INDEX messages_sender ON messages (sender, sent, id);
    CREATE INDEX messages_receiver ON messages (receiver, sent, id);
"""


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute(
            "CREATE TABLE messages (id INTEGER PRIMARY KEY, sender, receiver, sent, body)"
        )
        yield opened


@pytest.mark.parametrize("indexed", [False, True])
@pytest.mark.parametrize("count", [0, 1, 150])
def test_the_same_rows_in_the_same_order(connection, count, indexed):
    pick = random.Random(count)
    people = ["ada", "bo", None]
    connection.executemany(
        "INSERT INTO messages (sender, receiver, sent, body) VALUES (?, ?, ?, 'same')",
        (
            (pick.choice(people), pick.choice(people), pick.choice([None, 1, 2, 3]))
            for _ in range(count)
        ),
    )
    if indexed:
        connection.executescript(INDEXES)
    for value in ("ada", "nobody", None):
        for limit in (None, 0, 1, 10, 1000):
            options = {**OPTIONS, "limit": limit}
            rows = either_column(connection, *NAMES, value, **options)
            assert rows == baseline.either_column(connection, *NAMES, value, **options)
            assert len({row[0] for row in rows}) == len(rows)


def test_a_match_in_both_columns_comes_once_and_a_null_is_no_obstacle(connection):
    connection.executemany(
        "INSERT INTO messages (sender, receiver, sent) VALUES (?, ?, 1)",
        [("ada", "ada"), (None, "ada"), ("ada", None), (None, None), ("bo", "bo")],
    )
    rows = either_column(connection, *NAMES, "ada", key="id", order_by="sent")
    assert rows == [(3, 1), (2, 1), (1, 1)]


def test_nothing_is_sorted(connection):
    connection.executescript(INDEXES)
    statements = []
    connection.set_trace_callback(statements.append)
    either_column(connection, *NAMES, "ada", **OPTIONS, limit=5)
    connection.set_trace_callback(None)
    plan = [row[-1] for row in connection.execute(f"EXPLAIN QUERY PLAN {statements[0]}")]
    assert any("messages_sender (sender=?)" in line for line in plan)
    assert any("messages_receiver (receiver=?)" in line for line in plan)
    assert not any("TEMP B-TREE" in line or "SCAN messages" in line for line in plan)


def test_the_work_does_not_grow_with_the_matches():
    steps = {}
    for count in (500, 5000):
        with closing(open_mail(count)) as connection:
            for function in (baseline.either_column, either_column):
                steps[function, count] = find(function, connection).steps
    assert steps[either_column, 5000] <= steps[either_column, 500] + 100
    assert steps[baseline.either_column, 5000] > steps[baseline.either_column, 500] * 4


def test_wrong_arguments(connection):
    with pytest.raises(ValueError, match="limit"):
        either_column(connection, *NAMES, 1, **OPTIONS, limit=-1)
    with pytest.raises(ValueError, match="plain"):
        either_column(connection, "messages", "sender OR 1", "receiver", 1, **OPTIONS)
    with pytest.raises(sqlite3.OperationalError):
        either_column(connection, "messages", "missing", "receiver", 1, **OPTIONS)
