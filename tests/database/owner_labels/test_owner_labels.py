from contextlib import ExitStack

import pytest

psycopg = pytest.importorskip("psycopg")

from psycopg.pq import TransactionStatus  # noqa: E402

from velopt.database import (  # noqa: E402
    connections_by_owner,
    labelled_connect,
    owner_label,
    relabel,
)
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.owner_labels import baseline  # noqa: E402

pytestmark = pytest.mark.postgres
needs_server = pytest.mark.skipif(unavailable() is not None, reason=str(unavailable()))


@pytest.fixture
def db():
    with scratch() as place:
        yield place
        assert place.none_left()


def kept(connection):
    """The name as the server shows it to others."""
    return connection.execute(
        "SELECT application_name FROM pg_stat_activity WHERE pid = pg_backend_pid()"
    ).fetchone()[0]


@pytest.mark.parametrize(
    ("service", "purpose", "expected"),
    [
        ("shop", "checkout", "shop/checkout"),
        ("shop", "", "shop"),
        ("Müşteri Servisi", "gece/raporu", "Musteri-Servisi/gece-raporu"),
        ("a\nb\x00c", "漢字", "a-b-c"),
        ("  x  ", "'; DROP TABLE x; --", "x/DROP-TABLE-x"),
        ("s" * 100, "p" * 100, "s" * 40 + "/" + "p" * 22),
        ("host:5432", "v1.2_b", "host:5432/v1.2_b"),
    ],
)
def test_labels_are_plain_and_short(service, purpose, expected):
    assert owner_label(service, purpose) == expected


@pytest.mark.parametrize("service", ["", " ", "漢字", "/"])
def test_a_label_needs_a_service(service):
    with pytest.raises(ValueError, match="service"):
        owner_label(service, "purpose")


@needs_server
def test_the_server_keeps_the_label_as_it_is(db):
    for service, purpose in (("shop", "checkout"), ("s" * 100, "p" * 100), ("Güneş", "a b")):
        dsn = psycopg.conninfo.make_conninfo(db.dsn, application_name="other")
        with labelled_connect(dsn, service, purpose, autocommit=True) as connection:
            assert kept(connection) == owner_label(service, purpose)
            assert connection.autocommit


@needs_server
def test_connections_are_counted_by_owner_and_state(db):
    with ExitStack() as opened:
        for purpose, state in (("a", "idle"), ("a", "idle"), ("a", "open"), ("b", "failed")):
            connection = opened.enter_context(labelled_connect(db.dsn, db.name, purpose))
            if state == "failed":
                with pytest.raises(psycopg.errors.DivisionByZero):
                    connection.execute("SELECT 1 / 0")
            elif state == "open":
                connection.execute("SELECT 1")
        opened.enter_context(psycopg.connect(db.dsn, application_name=db.name))
        admin = opened.enter_context(db.connect())
        report = connections_by_owner(admin)
    mine = {(g.purpose, g.state): g.count for g in report.groups if g.service == db.name}
    assert mine == {
        ("a", "idle"): 2,
        ("a", "idle in transaction"): 1,
        ("b", "idle in transaction (aborted)"): 1,
        ("", "idle"): 1,
        ("", "active"): 1,  # the one that asks
    }
    counts = [group.count for group in report.groups]
    assert counts == sorted(counts, reverse=True) and report.used == sum(counts)
    assert 0 < report.limit < 100_000 and all(g.longest_seconds is not None for g in report.groups)


@needs_server
def test_connections_without_a_label_are_shown_as_such(db):
    role = f"{db.name}_app"
    db.admin.execute(f"CREATE ROLE {role} LOGIN PASSWORD 'only-for-this-test'")
    try:
        dsn = psycopg.conninfo.make_conninfo(db.dsn, user=role, password="only-for-this-test")
        with (
            baseline.connect(dsn, application_name="") as one,
            baseline.connect(dsn, application_name="", autocommit=True) as other,
            labelled_connect(db.dsn, db.name, "x"),
        ):
            one.execute("SELECT 1")
            for asking, state in (
                (db.admin, "idle in transaction"),
                (other, "idle in transaction"),
            ):
                groups = connections_by_owner(asking).groups
                unlabelled = [g for g in groups if g.user == role and g.state == state]
                assert [(g.service, g.count) for g in unlabelled] == [(None, 1)]
            # An ordinary user sees the labels of others, and not what they do.
            (foreign,) = [g for g in connections_by_owner(other).groups if g.service == db.name]
            assert (foreign.purpose, foreign.state, foreign.count) == ("x", "hidden", 1)
            assert foreign.longest_seconds is None
            # Nobody is lost: both see the same number of connections, up to those of strangers.
            assert sum(baseline.connections_by_state(db.admin).values()) >= 4
    finally:
        db.admin.execute(f"DROP ROLE {role}")


@needs_server
@pytest.mark.parametrize("autocommit", [True, False])
def test_relabel_sends_nothing_if_the_label_is_right(db, autocommit):
    with labelled_connect(db.dsn, "shop", "a", autocommit=autocommit) as connection:
        sent = []
        execute = connection.execute
        connection.execute = lambda *arguments: sent.append(arguments) or execute(*arguments)
        relabel(connection, "shop", "a")
        assert sent == []
        relabel(connection, "shop", "b")
        relabel(connection, "shop", "b")
        assert len(sent) == 1
        assert connection.info.transaction_status == TransactionStatus.IDLE
        assert connection.autocommit == autocommit
        connection.rollback()
        assert kept(connection) == "shop/b"


@needs_server
def test_relabel_in_a_transaction_goes_with_it(db):
    with labelled_connect(db.dsn, "shop", "a", autocommit=True) as connection:
        with connection.transaction(force_rollback=True):
            relabel(connection, "shop", "b")
            assert kept(connection) == "shop/b"
        assert kept(connection) == "shop/a"
        relabel(connection, "shop", "b")  # the client has noticed that the old one is back
        assert kept(connection) == "shop/b"
        with connection.transaction():
            relabel(connection, "shop", "c")
        assert kept(connection) == "shop/c"


@needs_server
@pytest.mark.skipif(not psycopg.Pipeline.is_supported(), reason="libpq without pipelines")
def test_relabel_travels_with_the_next_query_in_a_pipeline(db):
    with labelled_connect(db.dsn, "shop", "a", autocommit=True) as connection:
        with connection.pipeline():
            relabel(connection, "shop", "b")
            # Nothing has been answered yet, so nothing was waited for.
            assert connection.info.parameter_status("application_name") == "shop/a"
            found = connection.execute(
                "SELECT application_name FROM pg_stat_activity WHERE pid = pg_backend_pid()"
            )
        assert found.fetchone() == ("shop/b",)
        assert connection.info.parameter_status("application_name") == "shop/b"
