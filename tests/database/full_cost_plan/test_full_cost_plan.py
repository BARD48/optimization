import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import explain_with_output  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.full_cost_plan import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]
WAYS = ["server", "client"]


@pytest.fixture(scope="module")
def db():
    with scratch() as place:
        with place.connect() as connection:
            connection.execute("CREATE TABLE doc (id integer PRIMARY KEY, body text)")
            connection.execute("ALTER TABLE doc ALTER body SET STORAGE EXTERNAL")
            connection.execute(
                "INSERT INTO doc SELECT n, repeat('x', 10240) FROM generate_series(1, 50) n"
            )
        yield place
        assert place.none_left()


@pytest.fixture(params=[True, False], ids=["autocommit", "transactions"])
def connection(db, request):
    with db.connect(autocommit=request.param) as connection:
        if connection.info.server_version < 170_000:
            pytest.skip("the server cannot measure the output")
        yield connection


def count(connection):
    return connection.execute("SELECT count(*) FROM doc").fetchone()[0]


@pytest.mark.parametrize("binary", [False, True])
@pytest.mark.parametrize("way", WAYS)
def test_the_size_of_the_output_is_known(connection, way, binary):
    full = explain_with_output(
        *(connection, "SELECT body FROM doc WHERE id > %s", (10,)), binary=binary, measured_by=way
    )
    assert full.measured_by == way and full.plan["Actual Rows"] == 40
    assert 40 * 10240 <= full.output_bytes <= 40 * 10240 * 1.01 + 1024
    assert 0 <= full.output_ms <= full.run_ms


def test_the_usual_plan_never_fetches_the_long_values(connection):
    def pages(part):
        return part["Shared Hit Blocks"] + part["Shared Read Blocks"]

    narrow = baseline.explain(connection, "SELECT id FROM doc")
    wide = baseline.explain(connection, "SELECT id, body FROM doc")
    assert "Serialization" not in wide
    assert abs(pages(wide["Plan"]) - pages(narrow["Plan"])) < 5
    row = connection.execute(
        "EXPLAIN (ANALYZE, BUFFERS, SERIALIZE TEXT, FORMAT JSON) SELECT id, body FROM doc"
    ).fetchone()
    assert pages(row[0][0]["Serialization"]) >= 50  # a page of long values for each row, at least


def test_the_way_follows_the_version_of_the_server(connection):
    assert explain_with_output(connection, "SELECT 1").measured_by == "server"

    class Older:
        """The same connection to a server that says it is older."""

        class info:
            server_version = 160_004

        def __getattr__(self, name):
            return getattr(connection, name)

    full = explain_with_output(Older(), "SELECT body FROM doc")
    assert full.measured_by == "client" and full.output_bytes == 50 * 10240
    with pytest.raises(ValueError, match="17"):
        explain_with_output(Older(), "SELECT 1", measured_by="server")


@pytest.mark.parametrize("way", WAYS)
def test_writes_are_undone(connection, way):
    insert = "INSERT INTO doc SELECT n, %s FROM generate_series(100, 109) n RETURNING body"
    full = explain_with_output(connection, insert, ("y" * 5000,), measured_by=way)
    assert full.plan["Node Type"] == "ModifyTable" and full.output_bytes >= 48 * 1024
    full = explain_with_output(connection, "DELETE FROM doc", measured_by=way)
    assert full.output_bytes == 0
    assert count(connection) == 50


@pytest.mark.parametrize("way", WAYS)
def test_inside_a_transaction_only_the_statement_is_undone(connection, way):
    with connection.transaction(force_rollback=True):
        connection.execute("DELETE FROM doc WHERE id = 1")
        explain_with_output(connection, "DELETE FROM doc WHERE id > %s", (5,), measured_by=way)
        assert count(connection) == 49
    assert count(connection) == 50


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize("second", ["DELETE FROM doc", "COMMIT; DELETE FROM doc"])
def test_a_second_statement_never_runs(connection, way, second):
    with pytest.raises(psycopg.errors.SyntaxError):
        explain_with_output(connection, f"SELECT 1; {second}", measured_by=way)
    assert count(connection) == 50


@pytest.mark.parametrize("way", WAYS)
def test_an_error_is_raised_and_the_connection_goes_on(connection, way):
    for wrong, error in (
        ("SELECT 1 / (id - 1) FROM doc", psycopg.errors.DivisionByZero),
        ("SELECT nothing FROM doc", psycopg.errors.UndefinedColumn),
        ("VACUUM doc", psycopg.errors.SyntaxError),
    ):
        with pytest.raises(error):
            explain_with_output(connection, wrong, measured_by=way)
        assert count(connection) == 50


def test_empty_results_and_null(connection):
    for way in WAYS:
        for query in ("SELECT body FROM doc WHERE id < 0", "SELECT NULL"):
            assert explain_with_output(connection, query, measured_by=way).output_bytes <= 1024
