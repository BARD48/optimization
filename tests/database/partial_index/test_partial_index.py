import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.partial_index import NotSelective, ensure_partial_index
from velopt.database.partial_index.baseline import rare_rows

FAILED = "state = 'failed'"


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute(
            "CREATE TABLE jobs (id INTEGER PRIMARY KEY, created INTEGER, state TEXT, payload TEXT)"
        )
        yield opened


def fill(connection, states, seed=1):
    pick = random.Random(seed)
    connection.executemany(
        "INSERT INTO jobs (created, state, payload) VALUES (?, ?, ?)",
        ((pick.choice([None, 1, 2, 3, 500]), state, "x" * 100) for state in states),
    )
    connection.commit()


def plan(connection, sql, parameters=()):
    return " / ".join(
        row[-1] for row in connection.execute(f"EXPLAIN QUERY PLAN {sql}", parameters)
    )


def indexes(connection):
    return [r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='index'")]


@pytest.mark.parametrize("condition", [FAILED, "state IS NULL", "state = 'failed' AND created > 1"])
@pytest.mark.parametrize("count", [0, 1, 400])
def test_the_same_rows_with_and_without(connection, count, condition):
    pick = random.Random(count)
    fill(connection, pick.choices(["done", "failed", None], [90, 5, 5], k=count))
    before = rare_rows(connection, "jobs", ("created", "id"), condition)
    index = ensure_partial_index(connection, "jobs", ("created", "id"), condition, max_share=1)
    assert index.created and index.condition == condition
    assert rare_rows(connection, "jobs", ("created", "id"), condition) == before


def test_the_plan_uses_it_only_for_the_same_condition(connection):
    fill(connection, ["failed" if n % 50 == 0 else "done" for n in range(1000)])
    query = "SELECT id, created FROM jobs WHERE {} ORDER BY created"
    assert "SCAN jobs" in plan(connection, query.format(FAILED))
    index = ensure_partial_index(connection, "jobs", ["created"], FAILED)
    served = plan(connection, query.format(index.condition))
    assert index.name in served and "TEMP B-TREE" not in served
    assert index.name in plan(connection, query.format(f"{FAILED} AND created > 5"))
    assert index.name not in plan(connection, query.format("state = 'done'"))
    assert index.name not in plan(connection, query.format("lower(state) = 'failed'"))


def test_the_index_follows_changes(connection):
    fill(connection, ["failed" if n % 50 == 0 else "done" for n in range(1000)])
    ensure_partial_index(connection, "jobs", ("created", "id"), FAILED)
    connection.execute("UPDATE jobs SET state = 'done' WHERE id = 1")
    connection.execute("UPDATE jobs SET state = 'failed' WHERE id = 2")
    connection.execute("DELETE FROM jobs WHERE id = 51")
    keys = {key for _, key in rare_rows(connection, "jobs", ("created", "id"), FAILED)}
    assert keys == {2, *range(101, 1001, 50)}


def test_a_common_condition_is_advised_against(connection):
    fill(connection, ["failed"] * 11 + ["done"] * 89)
    with pytest.raises(NotSelective, match=r"11\.0%.*10\.0%") as caught:
        ensure_partial_index(connection, "jobs", ["created"], FAILED)
    assert caught.value.share == pytest.approx(0.11)
    assert indexes(connection) == []
    connection.execute("UPDATE jobs SET state = 'done' WHERE id = 1")
    assert ensure_partial_index(connection, "jobs", ["created"], FAILED).created


def test_the_second_call_does_not_look_at_the_table(connection):
    fill(connection, ["done"] * 50)
    first = ensure_partial_index(connection, "jobs", ["created"], FAILED)
    connection.execute("UPDATE jobs SET state = 'failed'")
    statements = []
    connection.set_trace_callback(statements.append)
    second = ensure_partial_index(connection, "jobs", ["created"], FAILED)
    assert (second.name, second.created) == (first.name, False)
    assert len(statements) == 1 and "jobs WHERE" not in statements[0]
    assert indexes(connection) == [first.name]


def test_another_condition_gets_another_index(connection):
    one = ensure_partial_index(connection, "jobs", ["created"], FAILED)
    two = ensure_partial_index(connection, "jobs", ["created"], "state = 'lost'")
    assert sorted(indexes(connection)) == sorted([one.name, two.name]) and one.name != two.name


def test_it_joins_the_callers_transaction(connection):
    fill(connection, ["done"] * 20)
    connection.execute("BEGIN")
    ensure_partial_index(connection, "jobs", ["created"], FAILED)
    assert connection.in_transaction
    connection.rollback()
    assert indexes(connection) == []


def test_wrong_arguments_leave_no_index(connection):
    for table, columns in (("jobs; --", ["id"]), ("jobs", ['id" --']), ("jobs", [])):
        with pytest.raises(ValueError, match=r"plain|column"):
            ensure_partial_index(connection, table, columns, FAILED)
    for share in (0, -1, 1.1):
        with pytest.raises(ValueError, match="max_share"):
            ensure_partial_index(connection, "jobs", ["id"], FAILED, max_share=share)
    for columns, condition in ((["missing"], FAILED), (["id"], "missing = 1"), (["id"], "id = ?")):
        with pytest.raises(sqlite3.Error):
            ensure_partial_index(connection, "jobs", columns, condition)
    assert indexes(connection) == []
