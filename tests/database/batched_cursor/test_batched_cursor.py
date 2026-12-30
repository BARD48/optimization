import gc
import sqlite3
import tracemalloc
from contextlib import closing

import pytest

from velopt.database.batched_cursor import baseline, iter_batches

QUERY = "SELECT id, note FROM entries ORDER BY id"


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, note TEXT)")
        yield opened


def fill(connection, count, width=1):
    connection.executemany(
        "INSERT INTO entries (note) VALUES (?)",
        ((None if n % 5 == 0 else f"{n:07d}" * width,) for n in range(count)),
    )
    connection.commit()


@pytest.mark.parametrize("count", [0, 1, 6, 7, 8, 14, 50])
def test_the_same_batches_as_from_a_complete_result(connection, count):
    fill(connection, count)
    batches = list(iter_batches(connection, QUERY, size=7))
    assert batches == list(baseline.iter_batches(connection, QUERY, size=7))
    assert [row[0] for batch in batches for row in batch] == list(range(1, count + 1))
    assert all(len(batch) == 7 for batch in batches[:-1])


def test_parameters_by_position_and_by_name(connection):
    fill(connection, 10)
    by_position = list(iter_batches(connection, "SELECT id FROM entries WHERE id > ?", (7,)))
    by_name = list(iter_batches(connection, "SELECT id FROM entries WHERE id > :n", {"n": 7}))
    assert by_position == by_name == [[(8,), (9,), (10,)]]


def test_rows_come_as_the_connection_makes_them(connection):
    fill(connection, 2)
    connection.row_factory = sqlite3.Row
    assert next(iter_batches(connection, QUERY))[1]["id"] == 2


def test_one_state_of_the_database_while_another_connection_writes(tmp_path):
    path = tmp_path / "entries.db"
    with closing(sqlite3.connect(path)) as reader, closing(sqlite3.connect(path)) as writer:
        reader.execute("PRAGMA journal_mode = WAL")
        reader.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, note TEXT)")
        fill(reader, 30)
        seen = []
        for batch in iter_batches(reader, QUERY, size=10):
            seen += batch
            with writer:
                writer.execute("DELETE FROM entries WHERE id > 15")
                writer.execute(
                    "INSERT INTO entries (id, note) VALUES (?, 'new')", (len(seen) + 99,)
                )
        assert [key for key, _ in seen] == list(range(1, 31))
        assert reader.execute("SELECT count(*) FROM entries").fetchone()[0] < 30


def is_reading(connection):
    """An open read statement keeps its table from being dropped."""
    try:
        connection.execute("DROP TABLE entries")
    except sqlite3.OperationalError as error:
        assert "locked" in str(error)
        return True
    return False


def test_the_cursor_is_closed_after_an_early_exit(connection):
    fill(connection, 100)
    batches = iter_batches(connection, QUERY, size=10)
    next(batches)
    assert is_reading(connection)
    batches.close()
    assert not is_reading(connection)


def test_the_cursor_is_closed_when_the_loop_raises(connection):
    fill(connection, 100)
    with pytest.raises(RuntimeError), closing(iter_batches(connection, QUERY, size=10)) as batches:
        for _ in batches:
            raise RuntimeError("the reader gave up")
    assert not is_reading(connection)


def test_the_cursor_is_closed_when_the_database_raises_midway(connection):
    fill(connection, 100)

    def fails_late(key):
        if key > 25:
            raise ValueError("bad row")
        return key

    connection.create_function("fails_late", 1, fails_late)
    batches = iter_batches(connection, "SELECT fails_late(id) FROM entries", size=10)
    assert next(batches) and next(batches)
    with pytest.raises(sqlite3.OperationalError):
        next(batches)
    del batches
    assert not is_reading(connection)


def test_nothing_runs_before_the_first_batch(connection):
    batches = iter_batches(connection, "SELECT nothing FROM nowhere")
    with pytest.raises(sqlite3.OperationalError):
        next(batches)


@pytest.mark.parametrize("size", [0, -1])
def test_a_bad_size_is_refused_at_the_call(connection, size):
    with pytest.raises(ValueError, match="size"):
        iter_batches(connection, QUERY, size=size)


def test_the_peak_does_not_grow_with_the_result(connection):
    fill(connection, 5000, width=30)

    def peak(function):
        gc.collect()
        tracemalloc.start()
        try:
            for _ in function(connection, QUERY, size=100):
                pass
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    assert peak(iter_batches) * 10 < peak(baseline.iter_batches)
