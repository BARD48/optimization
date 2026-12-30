import random

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import hashed_relations, probe_by_key  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.force_keyed_probe import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

NEWEST = (
    "SELECT id FROM document d WHERE public OR EXISTS"
    " (SELECT 1 FROM share s WHERE s.document = d.id AND s.level >= %s)"
    " ORDER BY id DESC LIMIT 20"
)
JOIN = (
    "SELECT count(*), sum(s.level) FROM document d JOIN share s ON s.document = d.id"
    " WHERE d.id > %s"
)
SETTINGS = "SELECT {}".format(
    ", ".join(
        f"current_setting('{name}')"
        for name in ("work_mem", "hash_mem_multiplier", "enable_hashjoin")
    )
)


@pytest.fixture(scope="module")
def db():
    with scratch() as place:
        with place.connect() as connection:
            connection.execute("CREATE TABLE document (id integer PRIMARY KEY, public boolean)")
            connection.execute("CREATE TABLE share (document integer, level integer)")
            connection.execute(
                "INSERT INTO document SELECT n, n % 7 = 0 FROM generate_series(1, 3000) n"
            )
            connection.execute(
                "INSERT INTO share SELECT n % 3000 + 1, n % 4 FROM generate_series(1, 20000) n"
            )
            connection.execute("CREATE INDEX ON share (document, level)")
            connection.execute("ANALYZE document, share")
        yield place
        assert place.none_left()


@pytest.fixture
def connection(db):
    with db.connect() as connection:
        yield connection


def test_the_plan_changes_from_hash_to_key(connection):
    assert hashed_relations(connection, NEWEST, (2,)) == ["share"]
    assert hashed_relations(connection, NEWEST, (2,), keyed=True) == []
    assert hashed_relations(connection, JOIN, (0,)) != []
    assert hashed_relations(connection, JOIN, (0,), keyed=True) == []


def test_far_fewer_rows_are_read(connection):
    def pages(run):
        (row,) = run(connection, "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + NEWEST, (2,))
        plan = row[0][0]["Plan"]
        return plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]

    usual, keyed = pages(baseline.run), pages(probe_by_key)
    assert keyed > 0 and usual > 80
    assert keyed <= 20 * 4 * 3 + 10  # at most a lookup for each document that is looked at


@pytest.mark.parametrize("seed", range(3))
def test_the_rows_are_the_same(connection, seed):
    pick = random.Random(seed)
    for query in (NEWEST, JOIN):
        for _ in range(4):
            value = (pick.choice([0, 1, 3, 4, 2990, 5000]),)
            assert probe_by_key(connection, query, value) == baseline.run(connection, query, value)


def test_no_parameters_and_no_rows(connection):
    assert probe_by_key(connection, "SELECT 5 % 3") == [(2,)]
    assert probe_by_key(connection, "SELECT 1 WHERE false") == []
    assert probe_by_key(connection, "CREATE TEMP TABLE t (x integer)") == []
    assert probe_by_key(connection, "INSERT INTO t VALUES (%s) RETURNING x", (7,)) == [(7,)]
    assert connection.execute("SELECT x FROM t").fetchall() == [(7,)]


def test_the_settings_hold_for_the_statement_only(connection):
    before = connection.execute(SETTINGS).fetchone()
    assert probe_by_key(connection, SETTINGS) == [("64kB", "1", "off")]
    assert connection.execute(SETTINGS).fetchone() == before
    with pytest.raises(psycopg.errors.DivisionByZero):
        probe_by_key(connection, "SELECT 1 / 0")
    assert connection.execute(SETTINGS).fetchone() == before
    hashed_relations(connection, NEWEST, (2,), keyed=True)
    assert connection.execute(SETTINGS).fetchone() == before


@pytest.mark.parametrize("command", ["SET", "SET LOCAL"])
def test_values_somebody_had_set_are_back_inside_a_transaction(connection, command):
    before = connection.execute(SETTINGS).fetchone()
    with connection.transaction():
        connection.execute(f"{command} work_mem = '7MB'")
        connection.execute(f"{command} enable_hashjoin = 'on'")
        connection.execute(f"{command} hash_mem_multiplier = 3.5")
        assert probe_by_key(connection, SETTINGS) == [("64kB", "1", "off")]
        assert connection.execute(SETTINGS).fetchone() == ("7MB", "3.5", "on")
        with pytest.raises(psycopg.errors.DivisionByZero):
            probe_by_key(connection, "SELECT 1 / 0")
        assert connection.execute(SETTINGS).fetchone() == ("7MB", "3.5", "on")
    after = connection.execute(SETTINGS).fetchone()
    assert after == (before if command == "SET LOCAL" else ("7MB", "3.5", "on"))


def test_a_connection_that_is_not_in_autocommit_mode(db):
    with db.connect(autocommit=False) as connection:
        assert len(probe_by_key(connection, NEWEST, (2,))) == 20
        assert connection.info.transaction_status == psycopg.pq.TransactionStatus.IDLE
        assert connection.execute("SHOW work_mem").fetchone() != ("64kB",)
        assert len(probe_by_key(connection, NEWEST, (2,))) == 20
        assert connection.execute("SHOW work_mem").fetchone() != ("64kB",)


def test_no_stored_plan_carries_the_change_on(db):
    with db.connect(prepare_threshold=0) as connection:
        connection.execute("SET plan_cache_mode = force_generic_plan")
        for _ in range(3):
            baseline.run(connection, NEWEST, (2,))
            probe_by_key(connection, NEWEST, (2,))
        stored = connection.execute(
            "SELECT name FROM pg_prepared_statements WHERE statement LIKE '%share%'"
            " AND statement NOT LIKE '%pg_prepared%'"
        ).fetchall()
        assert len(stored) == 1  # the one of the usual query
        plan = connection.execute(f"EXPLAIN EXECUTE {stored[0][0]} (2)").fetchall()
        assert "hashed SubPlan" in str(plan)


def test_a_small_table_may_stay_hashed_and_a_nested_one_is_named(connection):
    connection.execute("CREATE TEMP TABLE few AS SELECT generate_series(1, 10) AS id")
    connection.execute("ANALYZE few")
    small = "SELECT id FROM document WHERE public OR id IN (SELECT id FROM few) LIMIT 5"
    assert hashed_relations(connection, small, keyed=True) == ["few"]
    nested = (
        "SELECT id FROM document WHERE public OR id IN"
        " (SELECT s.document FROM share s JOIN few ON few.id = s.level)"
    )
    assert hashed_relations(connection, nested) == ["few", "share"]
