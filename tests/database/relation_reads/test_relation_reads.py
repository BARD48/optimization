import json
from dataclasses import asdict, replace

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import ReadCounters, read_counters, read_shares  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.relation_reads import baseline  # noqa: E402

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
def connection(db):
    with db.connect() as connection:
        # Nobody else may visit the table: neither autovacuum nor several workers.
        connection.execute(
            "CREATE TABLE item WITH (autovacuum_enabled = off) AS"
            " SELECT n AS id, md5(n::text) AS note FROM generate_series(1, 5000) n"
        )
        yield connection


def cold(connection):
    """A new file for the table, written past the server's memory.

    An index is built last, by reading the table, so with one only the index is cold.
    """
    connection.execute("VACUUM FULL item")


def flush(connection):
    connection.execute("SELECT pg_stat_force_next_flush()")
    connection.execute("SELECT 1")


def look(connection, first):
    flush(connection)
    report = read_shares(connection, first)
    schema = connection.execute("SELECT current_schema()").fetchone()[0] + "."
    return report, {
        one.name.removeprefix(schema): one
        for one in report.relations
        if one.name.startswith(schema)
    }


def take(connection):
    flush(connection)
    return read_counters(connection)


def test_a_table_that_is_read_once_from_below(connection):
    cold(connection)
    first = take(connection)
    connection.execute("SELECT sum(length(note)) FROM item")
    report, mine = look(connection, first)
    size = connection.execute("SELECT pg_relation_size('item')").fetchone()[0]
    item = mine["item"]
    assert (item.kind, item.bytes, item.read) == ("table", size, size)
    assert item.times_read == 1 and item.from_memory < 0.1
    assert report.seconds > 0


def test_the_second_time_it_comes_from_memory(connection):
    cold(connection)
    connection.execute("SELECT sum(length(note)) FROM item")
    first = take(connection)
    for _ in range(3):
        connection.execute("SELECT sum(length(note)) FROM item")
    item = look(connection, first)[1]["item"]
    assert item.hit >= 2 * item.bytes and item.times_read < 0.5 and item.from_memory > 0.8


def test_an_index_counts_for_itself(connection):
    connection.execute("CREATE INDEX by_id ON item (id)")
    cold(connection)
    first = take(connection)
    connection.execute("SET enable_seqscan = off; SET enable_bitmapscan = off")
    connection.execute("SELECT note FROM item WHERE id = 77")
    index = look(connection, first)[1]["by_id"]
    assert index.kind == "index" and 0 < index.read < index.bytes


def test_long_values_go_by_the_name_of_their_table(connection):
    connection.execute("CREATE TABLE doc (id integer, body text)")
    connection.execute("ALTER TABLE doc ALTER body SET STORAGE EXTERNAL")
    connection.execute("INSERT INTO doc SELECT n, repeat('x', 9000) FROM generate_series(1, 20) n")
    first = take(connection)
    connection.execute("SELECT sum(length(body || '')) FROM doc")
    report, mine = look(connection, first)
    assert mine["doc (long values)"].hit > 0
    assert not [one.name for one in report.relations if one.name.startswith("pg_toast")]


def test_untouched_new_and_dropped_relations(connection):
    connection.execute("CREATE TABLE quiet AS SELECT 1 AS id")
    connection.execute("CREATE TABLE leaving AS SELECT 1 AS id")
    first = take(connection)
    connection.execute("DROP TABLE leaving")
    connection.execute("CREATE TABLE coming AS SELECT 1 AS id")
    connection.execute("SELECT * FROM coming")
    report, mine = look(connection, first)
    schema = connection.execute("SELECT current_schema()").fetchone()[0]
    assert f"{schema}.coming" in report.unknown and f"{schema}.leaving" in report.gone
    assert not {"quiet", "coming", "leaving"} & set(mine)
    assert f"{schema}.quiet" not in report.unknown + report.gone


def test_an_emptied_table_is_measured_by_its_former_size(connection):
    first = take(connection)
    before = connection.execute("SELECT pg_relation_size('item')").fetchone()[0]
    connection.execute("SELECT sum(length(note)) FROM item")
    connection.execute("TRUNCATE item")
    assert look(connection, first)[1]["item"].bytes == before


def test_after_a_reset_everything_is_unknown(db):
    # A database of its own, because the time of the reset belongs to all of it.
    db.admin.execute(f'CREATE DATABASE "{db.name}"')
    try:
        with psycopg.connect(db.dsn, dbname=db.name, options="", autocommit=True) as connection:
            connection.execute("CREATE TABLE item AS SELECT 1 AS id")
            first = take(connection)
            connection.execute("SELECT pg_stat_reset()")
            for _ in range(20):  # the counter is higher than before, and still says nothing
                connection.execute("SELECT * FROM item")
            flush(connection)
            report = read_shares(connection, first)
            assert report.relations == [] and "public.item" in report.unknown
    finally:
        db.admin.execute(f'DROP DATABASE "{db.name}" WITH (FORCE)')


def test_a_counter_that_fell_is_unknown(connection):
    first = take(connection)
    raised = {oid: [*row[:2], row[2] + 10**9, *row[3:]] for oid, row in first.relations.items()}
    connection.execute("SELECT count(*) FROM item")
    report, mine = look(connection, replace(first, relations=raised))
    assert mine == {} and any(name.endswith(".item") for name in report.unknown)


def test_counters_can_be_stored_as_json(connection):
    first = ReadCounters(**json.loads(json.dumps(asdict(take(connection)))))
    connection.execute("SELECT count(*) FROM item")
    assert look(connection, first)[1]["item"].hit > 0


def test_the_baseline_is_a_ratio(connection):
    assert 0 <= baseline.hit_ratio(connection) <= 1
