import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.small_deletes import baseline, delete_in_batches


@pytest.fixture(params=["", None], ids=["implicit", "autocommit"])
def connection(request):
    with closing(sqlite3.connect(":memory:", isolation_level=request.param)) as opened:
        opened.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, code TEXT UNIQUE, day)")
        yield opened


def fill(connection, count, seed=1):
    pick = random.Random(seed)
    connection.executemany(
        "INSERT INTO events VALUES (?, ?, ?)",
        (
            (n - count, f"code {pick.random()}", pick.choice([None, 1, 2, 3]))
            for n in pick.sample(range(count * 2), count)
        ),
    )
    connection.commit()


def content(connection):
    return connection.execute("SELECT * FROM events ORDER BY id").fetchall()


@pytest.mark.parametrize("key", ["rowid", "id", "code"])
@pytest.mark.parametrize("size", [1, 7, 100, 1000])
@pytest.mark.parametrize("where", ["day < :day", "day IS NULL", "1 = 1", "1 = 0"])
def test_the_same_rows_are_left(connection, where, size, key):
    fill(connection, 90)
    values = {"day": 3} if ":" in where else None
    before, seen = content(connection), []
    deleted = delete_in_batches(
        connection, "events", where, values, key=key, size=size, progress=seen.append
    )
    left = content(connection)
    assert not connection.in_transaction
    assert deleted == len(before) - len(left) and seen == sorted(set(seen))
    assert seen[-1:] == ([deleted] if deleted else [])
    assert all(b - a <= size for a, b in zip([0, *seen], seen, strict=False))
    connection.execute("DELETE FROM events")
    connection.executemany("INSERT INTO events VALUES (?, ?, ?)", before)
    connection.commit()
    assert baseline.delete_in_batches(connection, "events", where, values) == deleted
    assert content(connection) == left


def test_an_empty_table(connection):
    assert delete_in_batches(connection, "events", "1 = 1") == 0


def test_other_writers_get_in_between(tmp_path):
    path = tmp_path / "log.db"
    with (
        closing(sqlite3.connect(path)) as cleaner,
        closing(sqlite3.connect(path, timeout=0)) as writer,
    ):
        cleaner.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, day)")
        cleaner.executemany("INSERT INTO events (day) VALUES (?)", [(1,)] * 50)
        cleaner.commit()
        between = []

        def write(deleted):
            with writer:
                writer.execute("INSERT INTO events (id, day) VALUES (?, 2)", (1000 + deleted,))
            between.append(deleted)

        assert delete_in_batches(cleaner, "events", "day = 1", size=10, progress=write) == 50
        assert between == [10, 20, 30, 40, 50]
        assert cleaner.execute("SELECT count(*) FROM events").fetchone() == (5,)


def test_it_stops_between_batches_and_can_go_on(connection):
    fill(connection, 90)
    done = []
    deleted = delete_in_batches(
        connection, "events", "1 = 1", size=20, progress=done.append, stop=lambda: len(done) == 2
    )
    assert deleted == 40 and len(content(connection)) == 50 and not connection.in_transaction
    assert delete_in_batches(connection, "events", "1 = 1", stop=lambda: True) == 0
    assert delete_in_batches(connection, "events", "1 = 1", size=20) == 50


@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt])
def test_an_error_between_batches_keeps_what_is_done(connection, error):
    fill(connection, 90)

    def fails(deleted):
        raise error

    with pytest.raises(error):
        delete_in_batches(connection, "events", "1 = 1", size=20, progress=fails)
    assert len(content(connection)) == 70 and not connection.in_transaction


def test_an_error_inside_a_batch_undoes_that_batch(connection):
    fill(connection, 90)
    last = content(connection)[30][0]
    connection.execute(
        f"CREATE TRIGGER keep BEFORE DELETE ON events WHEN OLD.id = {last} "
        "BEGIN SELECT raise(ABORT, 'this one stays'); END"
    )
    with pytest.raises(sqlite3.IntegrityError, match="this one stays"):
        delete_in_batches(connection, "events", "1 = 1", size=20)
    assert len(content(connection)) == 70 and not connection.in_transaction


def test_a_locked_table_is_reported_and_the_work_resumes(tmp_path):
    path = tmp_path / "log.db"
    with (
        closing(sqlite3.connect(path, timeout=0)) as cleaner,
        closing(sqlite3.connect(path)) as other,
    ):
        cleaner.execute("CREATE TABLE events (id INTEGER PRIMARY KEY)")
        cleaner.executemany("INSERT INTO events VALUES (?)", ((n,) for n in range(30)))
        cleaner.commit()

        def lock(deleted):
            other.execute("BEGIN IMMEDIATE")

        with pytest.raises(sqlite3.OperationalError, match="locked"):
            delete_in_batches(cleaner, "events", "1 = 1", size=10, progress=lock)
        other.rollback()
        assert not cleaner.in_transaction
        assert delete_in_batches(cleaner, "events", "1 = 1", size=10) == 20


def test_rows_that_stay_are_read_once(connection):
    fill(connection, 400)
    looked_at = []
    connection.create_function("old", 1, lambda key: looked_at.append(key) or key % 8 == 0)
    deleted = delete_in_batches(connection, "events", "old(id)", size=5)
    assert deleted > 20
    assert len(looked_at) <= 2 * 400 + deleted


def test_wrong_arguments(connection):
    with pytest.raises(ValueError, match="size"):
        delete_in_batches(connection, "events", "1 = 1", size=0)
    with pytest.raises(ValueError, match="plain"):
        delete_in_batches(connection, "events e", "1 = 1")
    with pytest.raises(sqlite3.OperationalError):
        delete_in_batches(connection, "events", "1 = 1", key="missing")
    connection.execute("BEGIN")
    with pytest.raises(RuntimeError, match="open"):
        delete_in_batches(connection, "events", "1 = 1")
