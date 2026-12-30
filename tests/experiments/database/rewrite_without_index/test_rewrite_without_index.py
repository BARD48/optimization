import random
import sqlite3
from contextlib import closing

import pytest

from experiments.database.rewrite_without_index import baseline, count_each, whole_table_reads

QUESTIONS = {
    "open": "state = 'open'",
    "late": "state = 'open' AND due < :today",
    "unassigned": "owner IS NULL",
}
TODAY = {"today": 20}
INDEXES = {"by_state": "state, due", "by_owner": "owner"}


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE cases (id INTEGER PRIMARY KEY, state, due, owner, body)")
        yield opened


def fill(connection, seed, count):
    pick = random.Random(seed)
    connection.executemany(
        "INSERT INTO cases (state, due, owner, body) VALUES (?, ?, ?, 'text')",
        (
            (
                pick.choice(["open", *["closed"] * 20, None]),
                pick.choice([None, *range(40)]),
                pick.choice([None, *range(1, 30)]),
            )
            for _ in range(count)
        ),
    )


def add_indexes(connection, *names):
    for name in names:
        connection.execute(f"CREATE INDEX {name} ON cases ({INDEXES[name]})")


def steps(connection, count):
    taken = 0

    def tick():
        nonlocal taken
        taken += 1
        return 0

    connection.set_progress_handler(tick, 1)
    count(connection, "cases", QUESTIONS, TODAY)
    connection.set_progress_handler(None, 0)
    return taken


@pytest.mark.parametrize("indexed", [False, True])
@pytest.mark.parametrize(("seed", "count"), [(0, 0), (1, 1), (2, 50), (3, 800)])
def test_both_forms_count_the_same(connection, seed, count, indexed):
    fill(connection, seed, count)
    if indexed:
        add_indexes(connection, *INDEXES)
    assert count_each(connection, "cases", QUESTIONS, TODAY) == baseline.count_each(
        connection, "cases", QUESTIONS, TODAY
    )


def test_only_the_pair_is_less_work(connection):
    fill(connection, 4, 1000)
    old = steps(connection, baseline.count_each)
    assert whole_table_reads(connection, "cases", QUESTIONS, TODAY) == len(QUESTIONS)
    add_indexes(connection, *INDEXES)
    assert steps(connection, baseline.count_each) == old
    assert steps(connection, count_each) < old / 5


@pytest.mark.parametrize(
    ("indexes", "reads"), [([], 3), (["by_state"], 1), (["by_owner"], 2), (list(INDEXES), 0)]
)
def test_whole_table_reads_follow_the_indexes(connection, indexes, reads):
    fill(connection, 5, 100)
    add_indexes(connection, *indexes)
    assert whole_table_reads(connection, "cases", QUESTIONS, TODAY) == reads


def test_reading_a_whole_index_is_not_reading_the_table(connection):
    add_indexes(connection, "by_owner")
    assert whole_table_reads(connection, "cases", {"all": "owner = owner + 0"}) == 0


def test_no_conditions_and_a_bad_name(connection):
    assert count_each(connection, "cases", {}) == {} == baseline.count_each(connection, "cases", {})
    assert whole_table_reads(connection, "cases", {}) == 0
    for function in (count_each, whole_table_reads):
        with pytest.raises(ValueError, match="not a plain"):
            function(connection, 'cases" --', QUESTIONS)
