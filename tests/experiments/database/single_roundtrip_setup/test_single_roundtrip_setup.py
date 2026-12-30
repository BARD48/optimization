import pytest

psycopg = pytest.importorskip("psycopg")

from experiments.database.single_roundtrip_setup import baseline, setup_session  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

SECURITY = {"app.tenant": "7", "default_transaction_read_only": "on"}
SETTINGS = {"statement_timeout": "1500", "app.note": "it's; -- \u00e7 %s", "work_mem": "9MB"}


@pytest.fixture
def db():
    with scratch() as place:
        yield place
        assert place.none_left()


def value(connection, name):
    return connection.execute("SELECT current_setting(%s, true)", (name,)).fetchone()[0]


@pytest.mark.parametrize("autocommit", [True, False])
def test_the_same_settings_as_one_by_one(db, autocommit):
    found = []
    for setup in (baseline.setup_session, setup_session):
        with db.connect(autocommit=autocommit) as connection:
            setup(connection, SECURITY, SETTINGS)
            assert connection.info.transaction_status == psycopg.pq.TransactionStatus.IDLE
            found.append({name: value(connection, name) for name in (*SECURITY, *SETTINGS)})
            connection.rollback()
            assert value(connection, "app.tenant") == "7"
    assert found[0] == found[1]
    assert found[1]["statement_timeout"] == "1500ms"
    assert found[1]["app.note"] == SETTINGS["app.note"]


def test_the_role_is_in_force_before_the_settings(db):
    role = f"{db.name}_low"
    db.admin.execute(f"CREATE ROLE {role}")
    try:
        with db.connect() as connection:
            before = value(connection, "role")
            # Only an administrator may change this one, and the new role is none.
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                setup_session(connection, {"role": role}, {"log_statement": "all"})
            assert value(connection, "role") == before  # nothing of it holds
            setup_session(connection, {"log_statement": "all"}, {"role": role})
            assert connection.execute("SELECT current_user").fetchone() == (role,)
    finally:
        db.admin.execute(f"DROP ROLE {role}")


def test_a_refused_value_leaves_nothing_behind(db):
    with db.connect() as connection:
        setup_session(connection, {"app.tenant": "1"}, {})
        with pytest.raises(psycopg.errors.InvalidParameterValue):
            setup_session(connection, {"app.tenant": "2"}, {"work_mem": "plenty"})
        with pytest.raises(psycopg.errors.UndefinedObject):
            setup_session(connection, {"app.tenant": "3"}, {"no_such_setting": "1"})
        assert value(connection, "app.tenant") == "1"


def test_inside_a_transaction_it_belongs_to_the_transaction(db):
    with db.connect(autocommit=False) as connection:
        connection.execute("SELECT 1")
        setup_session(connection, SECURITY, SETTINGS)
        assert value(connection, "app.tenant") == "7"
        connection.rollback()
        assert not value(connection, "app.tenant")


def test_a_name_that_is_given_twice_is_refused_and_nothing_needs_no_connection():
    with pytest.raises(ValueError, match="twice"):
        setup_session(None, {"app.tenant": "7"}, {"App.Tenant": "8"})
    setup_session(None, {}, {})
