import pytest

psycopg = pytest.importorskip("psycopg")

from experiments.database.per_table_maintenance import (  # noqa: E402
    baseline,
    compare_with_twin,
    read_upkeep,
    set_upkeep,
    upkeep_factor,
)
from velopt.database._postgres import scratch, unavailable  # noqa: E402

pytestmark = pytest.mark.postgres
needs_server = pytest.mark.skipif(unavailable() is not None, reason=str(unavailable()))


@pytest.fixture
def db():
    with scratch() as place:
        yield place
        assert place.none_left()


@pytest.fixture
def connection(db):
    with db.connect() as connection:
        connection.execute(
            "CREATE TABLE item (id integer PRIMARY KEY, n integer, note text)"
            " WITH (autovacuum_enabled = off)"
        )
        connection.execute("CREATE INDEX ON item (n)")
        connection.execute(
            "INSERT INTO item SELECT n, n, repeat('x', 50) FROM generate_series(1, 4000) n"
        )
        connection.execute("VACUUM ANALYZE item")
        yield connection


def test_the_factor_follows_the_share_until_cleaning_would_never_pause():
    assert upkeep_factor(10**8, dead_per_hour=0) == 0.02
    assert upkeep_factor(10**8, dead_per_hour=10**6, share=0.05) == 0.05
    # Six percent of the table die in an hour, and half an hour should pass at least.
    assert upkeep_factor(10**6, dead_per_hour=60_000) == pytest.approx(0.03)
    assert upkeep_factor(10**6, dead_per_hour=60_000, shortest_minutes=60) == pytest.approx(0.06)
    assert upkeep_factor(1000, dead_per_hour=10**9) == 0.2  # never later than by default


@pytest.mark.parametrize(
    "options",
    [
        {"rows": 0},
        {"dead_per_hour": -1},
        {"share": 0},
        {"share": 1},
        {"shortest_minutes": 0},
    ],
)
def test_impossible_numbers(options):
    with pytest.raises(ValueError, match="positive"):
        upkeep_factor(**{"rows": 100, "dead_per_hour": 1, **options})


@needs_server
def test_it_is_read_back_and_can_be_removed(connection):
    before = read_upkeep(connection, "item")
    assert not before.of_this_table and before.rows == 4000
    if (before.factor, before.threshold) == (0.2, 50):  # as the server is delivered
        assert before.due_at == baseline.due_at(4000)
    after = set_upkeep(connection, "item", 0.015)
    assert after.of_this_table and after.factor == 0.015
    assert after.due_at == pytest.approx(before.threshold + 60)
    options = connection.execute(
        "SELECT reloptions FROM pg_class WHERE oid = 'item'::regclass"
    ).fetchone()[0]
    assert sorted(options) == ["autovacuum_enabled=off", "autovacuum_vacuum_scale_factor=0.015"]
    assert set_upkeep(connection, "item", None) == before


@needs_server
def test_dead_rows_are_counted(connection):
    connection.execute("UPDATE item SET n = -n WHERE id <= 1000")
    connection.execute("SELECT pg_stat_force_next_flush()")
    assert read_upkeep(connection, "item").dead == 1000


@needs_server
def test_nobody_waits_for_the_change(db, connection):
    with db.connect() as writer, writer.transaction():
        writer.execute("UPDATE item SET n = 0 WHERE id = 1")
        connection.execute("SET lock_timeout = '2s'")
        assert set_upkeep(connection, "item", 0.01).factor == 0.01


@needs_server
def test_the_twin_shows_dead_space_and_leaves_nothing(connection):
    fresh = compare_with_twin(connection, "item")
    assert fresh.bytes > 0 and fresh.bloat < 0.15
    connection.execute("UPDATE item SET n = -n")
    grown = compare_with_twin(connection, "item")
    assert grown.bytes > fresh.bytes * 1.5 and grown.bloat > 0.3
    assert grown.twin_bytes == pytest.approx(fresh.twin_bytes, rel=0.05)
    assert connection.execute("SELECT to_regclass('pg_temp.velopt_twin')").fetchone() == (None,)
    assert connection.execute("SELECT count(*), sum(n) FROM item").fetchone() == (4000, -8002000)


@needs_server
def test_other_tables_and_an_open_transaction(db, connection):
    connection.execute(
        'CREATE TABLE "Odd ""name" (id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,'
        " n integer, twice integer GENERATED ALWAYS AS (n * 2) STORED, note text NOT NULL)"
    )
    name = f'{db.name}.Odd "name'
    assert compare_with_twin(connection, name).twin_bytes <= 5 * 8192  # nothing in it yet
    connection.execute(
        'INSERT INTO "Odd ""name" (n, note) SELECT n, \'x\' FROM generate_series(1, 500) n'
    )
    with connection.transaction():
        connection.execute("DELETE FROM item")
        assert compare_with_twin(connection, name).twin_bytes > 0
    assert connection.execute("SELECT count(*) FROM item").fetchone() == (0,)
    assert set_upkeep(connection, name, 0.1).factor == 0.1


@needs_server
def test_errors(connection):
    for factor in (-0.1, 101, float("nan")):
        with pytest.raises(ValueError, match="between"):
            set_upkeep(connection, "item", factor)
    for call in (compare_with_twin, read_upkeep):
        with pytest.raises(psycopg.errors.UndefinedTable):
            call(connection, "missing")
