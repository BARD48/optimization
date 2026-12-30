import contextlib
import secrets
import threading
import time

import pytest

psycopg = pytest.importorskip("psycopg")

from psycopg.conninfo import make_conninfo  # noqa: E402

from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.session_samples import SessionSampler, with_statement_totals  # noqa: E402
from velopt.database.session_samples.workload import prepare  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def db():
    with scratch() as place:
        with place.connect() as connection:
            prepare(connection)
        yield place
        assert place.none_left()


def until(db, condition):
    end = time.monotonic() + 5
    query = "SELECT 1 FROM pg_stat_activity WHERE application_name LIKE 'test-%%' AND " + condition
    while db.admin.execute(query, ()).fetchone() is None:
        assert time.monotonic() < end
        time.sleep(0.01)


@contextlib.contextmanager
def trouble(db):
    """An open transaction, a session waiting for it, a sleeping one and a failed one."""
    opened = [
        db.connect(application_name=f"test-{n}") for n in ("holder", "waiter", "sleep", "bad")
    ]
    holder, waiter, sleeper, bad = opened
    threads = []
    try:
        for connection in (holder, bad):
            connection.execute("BEGIN")
        holder.execute("UPDATE account SET balance = 4711 WHERE id = 1")
        with pytest.raises(psycopg.errors.UndefinedColumn):
            bad.execute("SELECT hunter2 FROM account")
        for connection, query in (
            (waiter, "UPDATE account SET balance = 815 WHERE id = 1"),
            (sleeper, "SELECT pg_sleep(10), 'hunter2'"),
        ):
            threads.append(threading.Thread(target=swallow, args=(connection, query)))
            threads[-1].start()
        until(db, "wait_event_type = 'Lock'")
        until(db, "wait_event = 'PgSleep'")
        yield
    finally:
        sleeper.cancel_safe(timeout=5)
        holder.execute("ROLLBACK")
        for thread in threads:
            thread.join(10)
        for connection in opened:
            connection.close()


def swallow(connection, query):
    with contextlib.suppress(psycopg.errors.QueryCanceled):
        connection.execute(query)


def groups(report):
    return {
        g.application.removeprefix("test-"): g
        for g in report.groups
        if g.application.startswith("test-")
    }


def test_waits_sleeps_and_open_transactions_are_told_apart(db):
    with trouble(db):
        sampler = SessionSampler(db.connect, label="test-sampler")
        try:
            for _ in range(3):
                assert sampler.sample()
            report = sampler.report()
        finally:
            sampler.close()
    seen = groups(report)
    assert set(seen) == {"holder", "waiter", "sleep", "bad"}  # not the sampler itself
    assert (seen["waiter"].activity, seen["waiter"].wait_type) == ("waiting", "Lock")
    assert (seen["sleep"].activity, seen["sleep"].wait_event) == ("waiting", "PgSleep")
    assert seen["holder"].activity == "idle in transaction"
    assert seen["holder"].statement == "UPDATE account SET balance = ? WHERE id = ?"
    assert seen["holder"].longest_transaction >= seen["holder"].longest_in_state > 0
    assert seen["bad"].statement == "SELECT ... (failed)"
    assert all(g.samples == 3 for g in seen.values())
    text = repr(report)
    assert not any(secret in text for secret in ("hunter2", "4711", "815"))


def test_the_connection_only_reads_and_is_labelled(db):
    made = []

    def connect():
        made.append(db.connect(autocommit=False))
        return made[-1]

    sampler = SessionSampler(connect, label="test-sampler")
    assert sampler.sample()
    assert made[0].autocommit
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        made[0].execute("INSERT INTO account VALUES (2, 0)")
    name = made[0].execute("SHOW application_name").fetchone()[0]
    assert name == "test-sampler"
    sampler.close()
    assert made[0].closed


def test_a_cut_connection_is_replaced(db):
    sampler = SessionSampler(db.connect, label="test-sampler")
    with contextlib.closing(sampler):
        assert sampler.sample()
        db.admin.execute(
            "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity"
            " WHERE application_name = 'test-sampler'"
        )
        assert not sampler.sample()
        assert sampler.sample()
        report = sampler.report()
    assert (report.samples, report.failed) == (2, 1)


def test_a_role_that_may_not_look_counts_hidden_sessions(db):
    role = f"velopt_{secrets.token_hex(6)}"
    password = secrets.token_urlsafe(16)
    db.admin.execute(f"CREATE ROLE {role} LOGIN PASSWORD '{password}'")
    try:
        with trouble(db):
            dsn = make_conninfo(db.dsn, user=role, password=password)
            sampler = SessionSampler(lambda: psycopg.connect(dsn))
            with contextlib.closing(sampler):
                assert sampler.sample()
                report = sampler.report()
        assert report.hidden >= 4 and not groups(report)
    finally:
        db.admin.execute(f"DROP ROLE {role}")


def test_the_thread_stops_and_closes_and_totals_may_be_missing(db):
    sampler = SessionSampler(db.connect, interval=0.01, label="test-sampler")
    with sampler.running():
        until(db, "application_name = 'test-sampler'")
    assert sampler.report().samples >= 1
    assert db.none_left()
    with db.connect() as connection:
        assert with_statement_totals(sampler.report(), connection) is None
        assert connection.execute("SELECT 1").fetchone() == (1,)


def test_query_identifiers_group_statements_that_differ_in_values(db):
    with db.connect(application_name="test-idle") as connection:
        connection.execute("SET compute_query_id = on")
        connection.execute("BEGIN")
        sampler = SessionSampler(db.connect)
        with contextlib.closing(sampler):
            for value in (1, 2):
                connection.execute("SELECT balance FROM account WHERE id = %s", (value,))
                assert sampler.sample()
            (group,) = groups(sampler.report()).values()
        connection.execute("ROLLBACK")
    assert group.samples == 2 and group.query_id is not None
