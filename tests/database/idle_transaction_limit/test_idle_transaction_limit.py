import time

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import (  # noqa: E402
    Unguarded,
    guard_role,
    guard_session,
    verify_idle_limit,
)
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.idle_transaction_limit import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def db():
    with scratch() as place:
        place.admin.execute(f"CREATE TABLE {place.name}.item AS SELECT 1 AS id, 0 AS n")
        yield place


@pytest.fixture
def role(db):
    name = f"{db.name}_app"
    db.admin.execute(f"CREATE ROLE {name} LOGIN PASSWORD 'only-for-this-test'")
    db.admin.execute(f"GRANT USAGE ON SCHEMA {db.name} TO {name}")
    db.admin.execute(f"GRANT ALL ON {db.name}.item TO {name}")
    yield name
    assert db.none_left()
    db.admin.execute(f"DROP OWNED BY {name}; DROP ROLE {name}")


def as_role(db, role):
    return psycopg.conninfo.make_conninfo(db.dsn, user=role, password="only-for-this-test")


def wait_for_the_end_of(db, pid):
    deadline = time.monotonic() + 10
    while db.admin.execute("SELECT 1 FROM pg_stat_activity WHERE pid = %s", (pid,)).fetchone():
        assert time.monotonic() < deadline
        time.sleep(0.005)


def test_a_forgotten_transaction_ends_and_its_lock_is_free(db):
    with db.connect() as other:
        other.execute("SET lock_timeout = '50ms'")
        with baseline.open_session(db.dsn) as forgotten:
            forgotten.execute("UPDATE item SET n = 10")
            with pytest.raises(psycopg.errors.LockNotAvailable):
                other.execute("UPDATE item SET n = n + 1")
            forgotten.rollback()

            guard_session(forgotten, 0.1)
            forgotten.execute("UPDATE item SET n = 10")
            wait_for_the_end_of(db, forgotten.info.backend_pid)
            other.execute("UPDATE item SET n = n + 1")
            assert other.execute("SELECT n FROM item").fetchone() == (1,)
            with pytest.raises(psycopg.errors.IdleInTransactionSessionTimeout):
                forgotten.execute("SELECT 1")
            assert forgotten.broken


def test_a_transaction_that_works_is_left_alone_however_long_it_takes(db):
    with db.connect() as connection:
        guard_session(connection, 0.5)
        with connection.transaction():
            connection.execute("UPDATE item SET n = 5")
            connection.execute("SELECT pg_sleep(0.7)")  # busy for longer than the limit
        assert connection.execute("SELECT n FROM item").fetchone() == (5,)


def test_a_session_that_is_idle_without_a_transaction_is_left_alone(db):
    with db.connect() as connection:
        guard_session(connection, 0.02)
        time.sleep(0.1)
        assert connection.execute("SELECT 1").fetchone() == (1,)


def test_a_role_passes_its_limit_on_to_new_sessions_only(db, role):
    with psycopg.connect(as_role(db, role)) as early:
        guard_role(db.admin, role, 45)
        with pytest.raises(Unguarded, match="for ever"):
            verify_idle_limit(early, 60)
        with psycopg.connect(as_role(db, role)) as late:
            assert verify_idle_limit(late, 60) == 45
            assert verify_idle_limit(late, 45) == 45
            with pytest.raises(Unguarded, match="45 s, more than 30 s"):
                verify_idle_limit(late, 30)
            guard_session(late, 10)
            assert verify_idle_limit(late, 30) == 10
            assert late.info.transaction_status == psycopg.pq.TransactionStatus.IDLE


def test_a_pool_replaces_the_connection_that_was_ended(db, role):
    pool_module = pytest.importorskip("psycopg_pool")
    guard_role(db.admin, role, 0.1)
    with pool_module.ConnectionPool(as_role(db, role), min_size=1, max_size=1) as pool:
        with pytest.raises(psycopg.Error), pool.connection() as connection:
            first = connection.info.backend_pid
            connection.execute("UPDATE item SET n = 10")
            wait_for_the_end_of(db, first)  # the program is somewhere else meanwhile
            connection.execute("SELECT 1")
        with pool.connection(timeout=10) as connection:
            assert connection.info.backend_pid != first
            assert connection.execute("SELECT n FROM item").fetchone() == (0,)


def test_the_limit_survives_a_rollback(db):
    with baseline.open_session(db.dsn) as connection:
        guard_session(connection, 7)
        connection.execute("SELECT 1")
        connection.rollback()
        assert verify_idle_limit(connection, 7) == 7


@pytest.mark.parametrize("seconds", [0, -1, 0.0001, 10**7])
def test_a_limit_that_is_none_is_refused(seconds):
    for guard in (lambda: guard_session(None, seconds), lambda: guard_role(None, "app", seconds)):
        with pytest.raises(ValueError, match="between"):
            guard()
