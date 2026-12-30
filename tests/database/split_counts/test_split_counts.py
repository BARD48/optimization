import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.split_counts import baseline, count_each

QUESTIONS = {
    "open": "state = 'open'",
    "late": "state = 'open' AND due < :today",
    "no owner": "owner IS NULL",
    "not closed": "state <> 'closed'",
    "all": "1 = 1",
    "none": "1 = 0",
}
SCHEMA = "CREATE TABLE cases (id INTEGER PRIMARY KEY, body TEXT, state TEXT, due INTEGER, owner)"


def fill(connection, count, seed=1):
    pick = random.Random(seed)
    connection.executemany(
        "INSERT INTO cases (body, state, due, owner) VALUES (?, ?, ?, ?)",
        (
            (
                "x" * 50,
                pick.choice(["open", "closed", "closed", None]),
                pick.choice([None, *range(20)]),
                pick.choice([None, 1, 2]),
            )
            for _ in range(count)
        ),
    )
    connection.commit()


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute(SCHEMA)
        yield opened


@pytest.mark.parametrize("indexed", [False, True])
@pytest.mark.parametrize("count", [0, 1, 2, 500])
def test_the_same_numbers(connection, count, indexed):
    fill(connection, count, seed=count)
    if indexed:
        connection.execute("CREATE INDEX cases_state ON cases (state, due)")
        connection.execute("CREATE INDEX cases_owner ON cases (owner)")
    counts = count_each(connection, "cases", QUESTIONS, {"today": 9})
    assert counts == baseline.count_each(connection, "cases", QUESTIONS, {"today": 9})
    assert list(counts) == list(QUESTIONS)
    assert counts["all"] == count and counts["none"] == 0


def test_every_count_is_answered_from_an_index(connection):
    fill(connection, 50)
    connection.execute("CREATE INDEX cases_state ON cases (state, due)")
    connection.execute("CREATE INDEX cases_owner ON cases (owner)")
    seen = []
    connection.set_trace_callback(seen.append)
    questions = {name: QUESTIONS[name] for name in ("open", "late", "no owner", "all")}
    count_each(connection, "cases", questions, {"today": 9})
    connection.set_trace_callback(None)
    assert len(seen) == 1
    plan = [row[-1] for row in connection.execute(f"EXPLAIN QUERY PLAN {seen[0]}")]
    reads = [line for line in plan if "cases" in line]
    assert len(reads) == 4 and all("COVERING INDEX" in line for line in reads)


def test_the_numbers_agree_while_another_connection_writes(tmp_path):
    path = tmp_path / "cases.db"
    with closing(sqlite3.connect(path)) as reader, closing(sqlite3.connect(path)) as writer:
        reader.execute("PRAGMA journal_mode = WAL")
        reader.execute(SCHEMA)
        fill(reader, 20)

        def write_now(value):
            with writer:
                writer.execute("INSERT INTO cases (state) VALUES ('open')")
            return value

        reader.create_function("write_now", 1, write_now)
        questions = {"before": "1 = 1", "while": "write_now(id) = id", "after": "1 = 1"}
        assert set(count_each(reader, "cases", questions).values()) == {20}
        assert count_each(reader, "cases", {"now": "1 = 1"}) == {"now": 40}


def test_no_questions(connection):
    assert count_each(connection, "cases", {}) == {} == baseline.count_each(connection, "cases", {})


def test_errors(connection):
    with pytest.raises(ValueError, match="plain"):
        count_each(connection, 'cases" --', QUESTIONS)
    with pytest.raises(sqlite3.Error):
        count_each(connection, "cases", {"late": "due < :today"})
    with pytest.raises(sqlite3.OperationalError):
        count_each(connection, "cases", {"x": "missing = 1"})
