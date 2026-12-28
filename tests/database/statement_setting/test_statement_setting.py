import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import with_setting  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.statement_setting import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def connection():
    with scratch() as place, place.connect() as opened:
        opened.execute("CREATE TABLE item (id integer PRIMARY KEY)")
        opened.execute("SET work_mem = '8MB'")
        yield opened


def value(connection, name="work_mem"):
    return connection.execute("SELECT current_setting(%s, true)", (name,)).fetchone()[0]


def test_the_block_has_the_value_and_the_session_keeps_its_own(connection):
    with with_setting(connection, "work_mem", "64MB") as same:
        assert same is connection
        assert value(connection) == "64MB"
        connection.execute("INSERT INTO item VALUES (1)")
    assert value(connection) == "8MB"
    assert connection.execute("SELECT id FROM item").fetchall() == [(1,)]
    # The usual way loses it.
    with baseline.session_setting(connection, "work_mem", "64MB"):
        assert value(connection) == "64MB"
    assert value(connection) not in ("8MB", "64MB")


def test_an_error_undoes_the_setting_and_the_writes(connection):
    with (
        pytest.raises(psycopg.errors.UniqueViolation),
        with_setting(connection, "work_mem", "64MB"),
    ):
        connection.execute("INSERT INTO item VALUES (1), (1)")
    assert value(connection) == "8MB"
    with pytest.raises(KeyError), with_setting(connection, "work_mem", "64MB"):
        connection.execute("INSERT INTO item VALUES (1)")
        raise KeyError("elsewhere")
    assert value(connection) == "8MB"
    assert connection.execute("SELECT id FROM item").fetchall() == []


def test_inside_a_transaction_the_value_ends_with_the_block_and_not_with_the_transaction(
    connection,
):
    with connection.transaction():
        connection.execute("SET LOCAL work_mem = '16MB'")
        with with_setting(connection, "work_mem", "64MB"):
            assert value(connection) == "64MB"
        assert value(connection) == "16MB"
        with (
            pytest.raises(psycopg.errors.DivisionByZero),
            with_setting(connection, "work_mem", "64MB"),
        ):
            connection.execute("INSERT INTO item VALUES (1)")
            connection.execute("SELECT 1 / 0")
        assert value(connection) == "16MB"
        connection.execute("INSERT INTO item VALUES (2)")  # the transaction goes on
    assert value(connection) == "8MB"
    assert connection.execute("SELECT id FROM item").fetchall() == [(2,)]


def test_blocks_can_be_nested(connection):
    with with_setting(connection, "work_mem", "64MB"):
        with with_setting(connection, "work_mem", "128MB"):
            with with_setting(connection, "enable_seqscan", "off"):
                assert (value(connection), value(connection, "enable_seqscan")) == ("128MB", "off")
            assert (value(connection), value(connection, "enable_seqscan")) == ("128MB", "on")
        assert value(connection) == "64MB"
    assert value(connection) == "8MB"


def test_it_works_without_autocommit(connection):
    connection.autocommit = False
    with with_setting(connection, "work_mem", "64MB"):
        connection.execute("INSERT INTO item VALUES (1)")
    connection.rollback()  # the block was a transaction of its own, and has committed
    assert connection.execute("SELECT id FROM item").fetchall() == [(1,)]
    assert value(connection) == "8MB"
    connection.rollback()


@pytest.mark.parametrize("text", ["'; DROP TABLE item; --", 'a"b', "a\\'b", "ğ 漢", ""])
def test_a_value_is_never_read_as_sql(connection, text):
    with with_setting(connection, "app.note", text):
        assert value(connection, "app.note") == text
    with (
        pytest.raises(psycopg.Error),
        with_setting(connection, "work_mem = '1GB'; DROP TABLE item; --", "1"),
    ):
        pytest.fail("there is no such setting")
    assert connection.execute("SELECT count(*) FROM item").fetchone() == (0,)


def test_a_setting_that_was_never_set_is_empty_afterwards(connection):
    with connection.transaction():
        with with_setting(connection, "app.fresh", "x"):
            assert value(connection, "app.fresh") == "x"
        assert not value(connection, "app.fresh")
    assert not value(connection, "app.fresh")


def test_numbers_and_booleans_are_accepted_and_wrong_values_refused(connection):
    with with_setting(connection, "statement_timeout", 5000):
        assert value(connection, "statement_timeout") == "5s"
    with with_setting(connection, "enable_seqscan", False):
        assert value(connection, "enable_seqscan") == "off"
    for name, wrong in (("work_mem", "much"), ("no_such_setting", "1")):
        with pytest.raises(psycopg.Error), with_setting(connection, name, wrong):
            pytest.fail("the server refused it")
        assert connection.execute("SELECT 1").fetchone() == (1,)
