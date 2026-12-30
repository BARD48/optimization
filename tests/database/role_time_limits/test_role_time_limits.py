import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import TimeLimitMissing, limit_role, verify_time_limit  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.role_time_limits import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def db():
    with scratch() as place:
        yield place
        assert place.none_left()


@pytest.fixture
def roles(db):
    """Two roles that exist for one test, and how to connect as one of them."""
    names = [f"{db.name}_{kind}" for kind in ("web", "maintenance")]
    for name in names:
        db.admin.execute(f"CREATE ROLE {name} LOGIN PASSWORD 'only-for-this-test'")
    yield names
    assert db.none_left()
    for name in names:
        db.admin.execute(f"DROP ROLE {name}")


def as_role(db, role, options=""):
    # The options of the test's own address would win over the limit of the role.
    conninfo = psycopg.conninfo.make_conninfo(
        db.dsn, user=role, password="only-for-this-test", options=options
    )
    return baseline.open_session(conninfo)


def test_a_statement_is_cut_and_the_connection_goes_on(db, roles):
    web, maintenance = roles
    limit_role(db.admin, web, 0.03)
    limit_role(db.admin, maintenance, 600)
    slow = "SELECT pg_sleep(0.1)"
    with as_role(db, web) as connection:
        assert verify_time_limit(connection, at_most=0.03) == 0.03
        with pytest.raises(psycopg.errors.QueryCanceled):
            connection.execute(slow)
        assert connection.execute("SELECT 1").fetchone() == (1,)
        with pytest.raises(psycopg.errors.QueryCanceled), connection.transaction():
            connection.execute(slow)
        assert connection.execute("SELECT 1").fetchone() == (1,)
    with as_role(db, maintenance) as connection:
        assert verify_time_limit(connection, at_most=600) == 600
        connection.execute(slow)


def test_a_role_without_a_limit_is_noticed(db, roles):
    with as_role(db, roles[0]) as connection:
        with pytest.raises(TimeLimitMissing, match="for ever"):
            verify_time_limit(connection, at_most=60)
        connection.execute("SET statement_timeout = '90s'")
        with pytest.raises(TimeLimitMissing, match=r"90 s and not at most 60 s \(source: session"):
            verify_time_limit(connection, at_most=60)


def test_the_connection_string_wins_and_the_error_says_so(db, roles):
    limit_role(db.admin, roles[0], 5)
    with (
        as_role(db, roles[0], options="-c statement_timeout=0") as connection,
        pytest.raises(TimeLimitMissing, match="source: client"),
    ):
        verify_time_limit(connection, at_most=5)


def test_sessions_that_exist_keep_what_they_have(db, roles):
    with as_role(db, roles[0]) as before:
        limit_role(db.admin, roles[0], 5)
        with pytest.raises(TimeLimitMissing):
            verify_time_limit(before, at_most=5)
        with as_role(db, roles[0]) as after:
            assert verify_time_limit(after, at_most=5) == 5


def test_the_limit_for_one_database_wins_and_both_can_be_removed(db, roles):
    role = roles[0]
    database = db.admin.info.dbname

    def limit():
        with as_role(db, role) as connection:
            return verify_time_limit(connection, at_most=1000)

    limit_role(db.admin, role, 5)
    limit_role(db.admin, role, 7, database=database)
    assert limit() == 7
    limit_role(db.admin, role, None, database=database)
    assert limit() == 5
    limit_role(db.admin, role, None)
    with pytest.raises(TimeLimitMissing):
        limit()


def test_a_role_that_cannot_log_in_would_have_no_effect(db, roles):
    group = f"{db.name}_group"
    db.admin.execute(f"CREATE ROLE {group} NOLOGIN; GRANT {group} TO {roles[0]}")
    try:
        with pytest.raises(ValueError, match="cannot log in"):
            limit_role(db.admin, group, 5)
        db.admin.execute(f"ALTER ROLE {group} SET statement_timeout = 5000")
        with as_role(db, roles[0]) as member, pytest.raises(TimeLimitMissing):
            verify_time_limit(member, at_most=5)  # this is why it is refused
    finally:
        db.admin.execute(f"DROP ROLE {group}")


def test_the_check_leaves_no_transaction_open(db, roles):
    limit_role(db.admin, roles[0], 5)
    with as_role(db, roles[0]) as connection:
        connection.autocommit = False
        verify_time_limit(connection, at_most=5)
        assert connection.info.transaction_status == psycopg.pq.TransactionStatus.IDLE


def test_bad_arguments_and_missing_rights(db, roles):
    for seconds in (0, -1, 0.0001, 1e9, float("nan")):
        with pytest.raises(ValueError, match="between"):
            limit_role(db.admin, roles[0], seconds)
    with pytest.raises(ValueError, match="no role"):
        limit_role(db.admin, 'x"; DROP ROLE y', 5)
    with (
        as_role(db, roles[0]) as connection,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        limit_role(connection, roles[1], 5)
