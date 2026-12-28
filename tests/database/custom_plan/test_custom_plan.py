import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import run_with_plan  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.custom_plan import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

QUERY = "SELECT id FROM job WHERE status = %s ORDER BY id DESC LIMIT 3"


@pytest.fixture(scope="module")
def place():
    with scratch() as place:
        with place.connect() as connection:
            connection.execute(
                "CREATE TABLE job AS SELECT n AS id, repeat('x', 100) AS note,"
                " CASE WHEN n <= 2 THEN 'failed' ELSE 'done' END AS status"
                " FROM generate_series(1, 10000) n"
            )
            connection.execute("CREATE INDEX by_id ON job (id)")
            connection.execute("CREATE INDEX by_status ON job (status)")
            connection.execute(
                "CREATE FUNCTION jobs(wanted text) RETURNS SETOF int LANGUAGE plpgsql AS"
                " 'BEGIN RETURN QUERY SELECT id FROM job WHERE status = wanted"
                " ORDER BY id DESC LIMIT 3; END'"
            )
            connection.execute("VACUUM ANALYZE job")
        yield place


@pytest.fixture
def session(place):
    with place.connect() as connection:
        yield connection


def counters(session):
    return session.execute(
        "SELECT name, generic_plans, custom_plans FROM pg_prepared_statements"
        " WHERE statement LIKE 'SELECT id FROM job%'"
    ).fetchone()


def mode(session):
    return session.execute("SELECT current_setting('plan_cache_mode')").fetchone()[0]


def warm(session):
    for _ in range(12):
        baseline.run(session, QUERY, ("done",))


def text(rows):
    return "\n".join(line for (line,) in rows)


def test_the_rows_are_the_same_with_every_plan(session):
    warm(session)
    for value, ids in (("done", [10_000, 9999, 9998]), ("failed", [2, 1]), ("?", [])):
        expected = [(number,) for number in ids]
        assert baseline.run(session, QUERY, (value,)) == expected
        assert run_with_plan(session, QUERY, (value,)) == expected
        assert run_with_plan(session, QUERY, (value,), plan="generic") == expected


def test_the_rare_value_gets_the_index_and_not_the_plan_for_all(session):
    warm(session)
    name, generic, _ = counters(session)
    assert generic > 0  # the server has given up looking at the values
    explain = f"EXPLAIN (COSTS OFF) EXECUTE {name}('failed')"

    automatic = text(session.execute(explain).fetchall())
    assert "using by_id" in automatic and "$1" in automatic  # past all the others
    chosen = text(run_with_plan(session, explain))
    assert "by_status" in chosen and "'failed'" in chosen
    assert "$1" in text(run_with_plan(session, explain, plan="generic"))


def test_the_server_counts_what_was_asked_for(session):
    run_with_plan(session, QUERY, ("done",), plan="generic")
    assert counters(session)[1:] == (1, 0)  # generic from the first call on
    for _ in range(12):
        run_with_plan(session, QUERY, ("done",))
    assert counters(session)[1:] == (1, 12)  # and custom however often it is called


def test_it_reaches_the_queries_inside_a_function(session):
    for _ in range(12):
        session.execute("SELECT jobs('done')")

    def rows_read():
        return session.execute(
            "SELECT idx_tup_fetch FROM pg_stat_xact_user_tables WHERE relid = 'job'::regclass"
        ).fetchone()[0]

    with session.transaction():
        before = rows_read()
        assert session.execute("SELECT jobs('failed')").fetchall() == [(2,), (1,)]
        automatic = rows_read() - before
        before = rows_read()
        assert run_with_plan(session, "SELECT jobs('failed')") == [(2,), (1,)]
        assert (automatic, rows_read() - before) == (10_000, 2)


def test_an_idle_connection_that_does_not_commit_by_itself(place):
    with place.connect(autocommit=False) as session:
        assert run_with_plan(session, QUERY, ("failed",)) == [(2,), (1,)]
        assert session.info.transaction_status == psycopg.pq.TransactionStatus.IDLE
        assert mode(session) == "auto"


def test_the_session_keeps_its_mode(session):
    assert mode(session) == "auto"
    run_with_plan(session, QUERY, ("failed",))
    assert mode(session) == "auto"
    session.execute("SET plan_cache_mode = 'force_generic_plan'")
    run_with_plan(session, QUERY, ("failed",))
    assert mode(session) == "force_generic_plan"


def test_an_open_transaction_keeps_its_mode_and_its_changes(session):
    session.execute("CREATE TEMP TABLE note (text text)")
    with session.transaction():
        session.execute("SET LOCAL plan_cache_mode = 'force_generic_plan'")
        session.execute("INSERT INTO note VALUES ('before')")
        run_with_plan(session, QUERY, ("failed",))
        assert mode(session) == "force_generic_plan"
        with pytest.raises(psycopg.errors.DivisionByZero):
            run_with_plan(session, "SELECT 1 / %s::int", (0,))
        assert mode(session) == "force_generic_plan"
        run_with_plan(session, "INSERT INTO note VALUES (%s)", ("after",))
    assert session.execute("SELECT text FROM note").fetchall() == [("before",), ("after",)]
    assert mode(session) == "auto"


def test_a_failed_query_leaves_no_transaction_and_no_mode(session):
    with pytest.raises(psycopg.errors.UndefinedTable):
        run_with_plan(session, "SELECT * FROM no_such_table")
    assert session.info.transaction_status == psycopg.pq.TransactionStatus.IDLE
    assert mode(session) == "auto"


def test_a_statement_without_rows_gives_none_and_is_committed(place):
    with place.connect(autocommit=False) as writer, place.connect() as reader:
        assert run_with_plan(writer, "CREATE TABLE made (id int)") == []
        assert run_with_plan(writer, "INSERT INTO made VALUES (%s)", (7,)) == []
        assert reader.execute("SELECT id FROM made").fetchall() == [(7,)]


def test_an_unknown_plan_is_refused():
    with pytest.raises(ValueError, match="custom, generic"):
        run_with_plan(None, QUERY, plan="best")
