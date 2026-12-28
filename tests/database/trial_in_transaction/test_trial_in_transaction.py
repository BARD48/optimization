import threading
import warnings

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import (  # noqa: E402
    LocksHeldWarning,
    TrialAbandoned,
    TrialCommitted,
    TrialRefused,
    check_statement,
    trial_change,
)
from velopt.database._postgres import scratch, unavailable  # noqa: E402

needs_server = pytest.mark.skipif(unavailable() is not None, reason=str(unavailable()))
INDEX = "CREATE INDEX job_owner ON job (owner)"
PLAN = "EXPLAIN (COSTS OFF) SELECT id FROM job WHERE owner = 7"


@pytest.mark.parametrize(
    "statement",
    [
        "create index concurrently i on t (a)",
        "DROP INDEX CONCURRENTLY i",
        "REINDEX INDEX CONCURRENTLY i",
        "  VACUUM t",
        "CREATE DATABASE d",
        "ALTER SYSTEM SET work_mem = '1GB'",
        "-- hello\nCOMMIT",
        "SELECT 1; commit",
        "/* x */ ROLLBACK",
        "prepare transaction 'x'",
        "DISCARD ALL",
    ],
)
def test_statements_that_cannot_be_rolled_back_are_refused(statement):
    with pytest.raises(TrialRefused):
        check_statement(statement)


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE INDEX i ON t (a)",
        "ALTER TABLE t ADD COLUMN concurrently_seen int",
        "SELECT 'commit; vacuum concurrently'",
        'CREATE INDEX "concurrently" ON t (a) -- CONCURRENTLY',
        "CREATE FUNCTION f() RETURNS int LANGUAGE sql AS $$ SELECT 1; $$",
        "PREPARE plan AS SELECT 1",
    ],
)
def test_words_inside_text_names_and_comments_do_not_count(statement):
    check_statement(statement)


def test_a_refused_change_never_connects_and_limits_are_checked():
    def connect():
        raise AssertionError("must not connect")

    with pytest.raises(TrialRefused):
        trial_change(connect, "VACUUM", lambda _: None)
    with pytest.raises(ValueError, match="positive"):
        trial_change(connect, [], lambda _: None, lock_timeout=0)


@pytest.fixture(scope="module")
def place():
    with scratch() as place:
        with place.connect() as connection:
            connection.execute(
                "CREATE TABLE job AS SELECT n AS id, n % 100 AS owner"
                " FROM generate_series(1, 5000) n"
            )
            connection.execute("ANALYZE job")
        yield place


def plan(session):
    return "\n".join(line for (line,) in session.execute(PLAN).fetchall())


def schema_state(place):
    with place.connect() as connection:
        return connection.execute(
            "SELECT relname FROM pg_class WHERE relnamespace = current_schema()::regnamespace"
            " ORDER BY 1"
        ).fetchall()


def quietly(*args, **kwargs):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", LocksHeldWarning)
        return trial_change(*args, **kwargs)


def nothing_left(place):
    assert place.none_left()
    assert not [t for t in threading.enumerate() if t.name == "trial-watcher"]


@needs_server
@pytest.mark.postgres
def test_the_plan_changes_inside_and_nothing_remains(place):
    before = schema_state(place)
    with pytest.warns(LocksHeldWarning, match="ShareLock on job") as warned:
        trial = trial_change(place.connect, [INDEX], plan)
    assert "job_owner" not in str(warned[0].message)  # a new object blocks nobody
    assert "job_owner" in trial.result
    assert ("job", "ShareLock") in trial.locks
    assert schema_state(place) == before
    with place.connect() as connection:
        assert "job_owner" not in plan(connection)
    nothing_left(place)


@needs_server
@pytest.mark.postgres
def test_reading_and_making_a_new_table_do_not_warn(place):
    with warnings.catch_warnings():
        warnings.simplefilter("error", LocksHeldWarning)
        trial = trial_change(place.connect, [], plan)
        trial_change(place.connect, ["CREATE TABLE brand_new (x int)"], plan)
    assert trial.locks == (("job", "AccessShareLock"),)


@needs_server
@pytest.mark.postgres
def test_a_lock_that_is_not_free_gives_up(place):
    with place.connect(autocommit=False) as writer:
        writer.execute("UPDATE job SET owner = owner WHERE id = 1")
        with pytest.raises(TrialAbandoned, match="not free"):
            trial_change(place.connect, [INDEX], plan, lock_timeout=0.1)
        writer.rollback()
    nothing_left(place)


def wait_until_blocked(place, pid_of_waiter):
    with place.connect() as connection:
        for _ in range(500):
            row = connection.execute(
                "SELECT cardinality(pg_blocking_pids(%s))", (pid_of_waiter,)
            ).fetchone()
            if row[0]:
                return
            threading.Event().wait(0.01)
    raise AssertionError("the writer never waited")


@needs_server
@pytest.mark.postgres
@pytest.mark.parametrize("busy", ["a statement is running", "the callback is idle"])
def test_a_waiting_writer_ends_the_trial(place, busy):
    go = threading.Event()
    written = threading.Event()
    with place.connect() as writer:

        def write():
            assert go.wait(5)
            writer.execute("UPDATE job SET owner = owner WHERE id = 1")
            written.set()

        thread = threading.Thread(target=write)
        thread.start()

        def inspect(session):
            go.set()
            if busy == "a statement is running":
                session.execute("SELECT pg_sleep(8)")
            else:
                wait_until_blocked(place, writer.info.backend_pid)
                assert written.wait(5), "the trial kept its lock"

        with pytest.raises(TrialAbandoned, match="waited"):
            trial_change(place.connect, [INDEX], inspect)
        thread.join(5)
        assert written.is_set() and not thread.is_alive()
    assert ("job_owner",) not in schema_state(place)
    nothing_left(place)


@needs_server
@pytest.mark.postgres
def test_an_error_inside_rolls_back_and_passes_through(place):
    with pytest.raises(KeyError):
        quietly(place.connect, [INDEX], lambda _: {}["x"])
    with pytest.raises(psycopg.errors.UndefinedColumn):
        quietly(place.connect, ["CREATE INDEX ON job (nope)"], plan)
    assert ("job_owner",) not in schema_state(place)
    nothing_left(place)


@needs_server
@pytest.mark.postgres
def test_a_callback_that_commits_is_found_out(place):
    with pytest.raises(TrialCommitted):
        quietly(
            place.connect,
            ["CREATE TABLE oops (x int)"],
            lambda session: session.execute("COMMIT"),
        )
    with place.connect() as connection:
        connection.execute("DROP TABLE oops")
    with pytest.raises(psycopg.ProgrammingError):
        quietly(place.connect, [], lambda session: session.commit())


@needs_server
@pytest.mark.postgres
def test_a_watcher_that_fails_gives_up_the_trial(place):
    sessions = []

    def connect():
        sessions.append(place.connect())
        return sessions[-1]

    def inspect(session):
        place.admin.execute("SELECT pg_terminate_backend(%s)", (sessions[0].info.backend_pid,))
        session.execute("SELECT pg_sleep(0.3)")

    with pytest.raises(TrialAbandoned, match="watching"):
        quietly(connect, [], inspect, check_every=0.02)
    nothing_left(place)
