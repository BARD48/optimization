import contextlib
import itertools
import sqlite3

import pytest

from velopt.database._postgres import scratch, unavailable
from velopt.measurement import CommitRefused, StateChanged, measure_rolled_back, sqlite_digest
from velopt.measurement.rolled_back_write import baseline
from velopt.measurement.rolled_back_write.example import close_open_jobs, jobs


@pytest.fixture
def connection():
    connection = jobs(400)
    yield connection
    connection.close()


def test_the_state_is_the_same_before_and_after(connection):
    before = sqlite_digest(connection)
    cost = measure_rolled_back(connection, close_open_jobs, repeats=4, digest=sqlite_digest)
    assert sqlite_digest(connection) == before
    assert cost.result == 200 and len(cost.seconds) == 4
    assert cost.rows_changed == 400  # the update and the history of the trigger
    assert not connection.in_transaction


def commit_method(db):
    db.commit()


def context_manager(db):
    with db:
        db.execute("UPDATE job SET owner = 0")


def sql_commit(db):
    db.execute("-- done\nCOMMIT")


def script(db):
    db.executescript("UPDATE job SET owner = 0;")


def swallowed(db):
    db.execute("UPDATE job SET owner = 0")
    with contextlib.suppress(sqlite3.DatabaseError):
        db.commit()


def rollback(db):
    db.rollback()


@pytest.mark.parametrize(
    "write", [commit_method, context_manager, sql_commit, script, swallowed, rollback]
)
def test_every_way_of_ending_the_transaction_is_caught(connection, write):
    before = sqlite_digest(connection)
    with pytest.raises(CommitRefused):
        measure_rolled_back(connection, write)
    assert sqlite_digest(connection) == before and not connection.in_transaction
    connection.execute("UPDATE job SET owner = 1")  # the guard is gone afterwards
    connection.commit()


def test_a_commit_prepared_before_the_guard_is_caught(connection):
    cursor = connection.cursor()
    cursor.execute("BEGIN")
    cursor.execute("COMMIT")  # now in the statement cache
    with pytest.raises(CommitRefused):
        measure_rolled_back(connection, lambda db: db.execute("COMMIT"))


def test_a_trigger_that_rolls_back_is_noticed(connection):
    connection.execute(
        "CREATE TRIGGER stop AFTER UPDATE ON job BEGIN SELECT RAISE(ROLLBACK, 'no'); END"
    )

    def write(db):
        with contextlib.suppress(sqlite3.IntegrityError):
            db.execute("UPDATE job SET owner = 0")

    with pytest.raises(CommitRefused, match="ended"):
        measure_rolled_back(connection, write)


def test_savepoints_of_the_write_code_are_allowed(connection):
    def write(db):
        db.execute("SAVEPOINT a")
        db.execute("UPDATE job SET owner = 0")
        db.execute("ROLLBACK TO a")
        db.execute("RELEASE a")

    measure_rolled_back(connection, write, digest=sqlite_digest)


def test_an_error_passes_through_and_is_rolled_back(connection):
    before = sqlite_digest(connection)

    def write(db):
        db.execute("DELETE FROM job")
        raise KeyError("boom")

    with pytest.raises(KeyError):
        measure_rolled_back(connection, write)
    assert sqlite_digest(connection) == before and not connection.in_transaction


def test_an_effect_that_escapes_is_reported(connection):
    other = []
    with pytest.raises(StateChanged):
        measure_rolled_back(connection, lambda db: other.append(1), digest=lambda _: len(other))


def test_only_the_write_is_timed(connection):
    ticks = itertools.count(step=10)
    cost = measure_rolled_back(
        connection, lambda _: None, repeats=3, clock=lambda: float(next(ticks))
    )
    assert cost.seconds == (10.0, 10.0, 10.0) and cost.median == 10.0


def test_an_open_transaction_and_no_repetition_are_refused(connection):
    with pytest.raises(ValueError, match="repeats"):
        measure_rolled_back(connection, close_open_jobs, repeats=0)
    connection.execute("BEGIN")
    with pytest.raises(ValueError, match="already"):
        measure_rolled_back(connection, close_open_jobs)


def test_the_toy_copy_sees_little_of_the_work(connection):
    toy = baseline.measure_on_copy(connection, close_open_jobs, sample_rows=10)
    real = measure_rolled_back(connection, close_open_jobs)
    assert toy.result == 5 and real.result == 200


@pytest.mark.postgres
@pytest.mark.skipif(unavailable() is not None, reason=str(unavailable()))
def test_on_postgresql():
    def rows(db):
        return db.execute("SELECT count(*), sum(x) FROM item").fetchone()

    with scratch() as place, place.connect() as connection:
        connection.execute("CREATE TABLE item AS SELECT generate_series(1, 100) AS x")
        cost = measure_rolled_back(
            connection, lambda db: db.execute("DELETE FROM item").rowcount, digest=rows
        )
        assert cost.result == 100 and cost.rows_changed is None and rows(connection)[0] == 100
        with pytest.raises(Exception, match=r"(?i)commit"):
            measure_rolled_back(connection, lambda db: db.commit())
        with pytest.raises(CommitRefused):
            measure_rolled_back(connection, lambda db: db.execute("COMMIT"))
        assert rows(connection)[0] == 100
