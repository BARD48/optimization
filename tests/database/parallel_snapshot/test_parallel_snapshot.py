import io
import threading
import time
from contextlib import contextmanager

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import export_tables  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.parallel_snapshot import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

TABLES = {"tiny": 1, "large": 900, "empty": 0, "middle": 300}


class Export:
    """Keeps what is written, and knows which tables were finished."""

    def __init__(self, before=lambda table: None):
        self.before, self.data, self.opened, self.failed = before, {}, [], []

    @contextmanager
    def __call__(self, table):
        self.opened.append(table)
        self.before(table)
        out = io.BytesIO()
        try:
            yield out
        except BaseException:
            self.failed.append(table)
            raise
        self.data[table] = out.getvalue()


@pytest.fixture
def db():
    with scratch() as place:
        with place.connect() as connection:
            for table, rows in TABLES.items():
                connection.execute(
                    f"CREATE TABLE {table} AS SELECT n AS id, 100 AS amount,"
                    f" 'tab\t\\ \u00e7' || n AS note FROM generate_series(1, {rows}) n"
                )
        yield place
        assert place.none_left()


@pytest.mark.parametrize("readers", [1, 2, 9])
def test_the_same_bytes_as_a_serial_export(db, readers):
    serial, parallel = Export(), Export()
    assert baseline.export_tables(db.connect, list(TABLES), serial) == TABLES
    assert export_tables(db.connect, list(TABLES), parallel, readers=readers) == TABLES
    assert parallel.data == serial.data
    assert len(parallel.data["large"].splitlines()) == 900


def test_all_tables_are_from_one_moment_while_somebody_writes(db):
    one_at_a_time = threading.Lock()
    with db.connect() as writer:

        def change(table):
            with one_at_a_time, writer.transaction():
                writer.execute("UPDATE large SET amount = amount - 7 WHERE id % 2 = 0")
                writer.execute("UPDATE middle SET amount = amount + 21")
                writer.execute("DELETE FROM tiny")
                writer.execute("INSERT INTO empty SELECT * FROM large")

        before = Export()
        export_tables(db.connect, list(TABLES), before)
        during = Export(before=change)
        assert export_tables(db.connect, list(TABLES), during, readers=3) == TABLES
        assert during.data == before.data
        after = Export()
        assert export_tables(db.connect, list(TABLES), after)["empty"] == 4 * 900
        assert after.data != before.data


def test_every_table_is_locked_until_the_last_one_is_done(db):
    refused = []
    one_at_a_time = threading.Lock()
    with db.connect() as other:
        other.execute("SET lock_timeout = '1ms'")

        def try_to_empty(_table):
            with one_at_a_time:
                for table in TABLES:
                    try:
                        other.execute(f"TRUNCATE {table}")
                    except psycopg.errors.LockNotAvailable:
                        refused.append(table)

        export = Export(before=try_to_empty)
        assert export_tables(db.connect, list(TABLES), export, readers=2) == TABLES
        assert sorted(refused) == sorted(list(TABLES) * 4)
        other.execute("TRUNCATE large")  # and free again afterwards


def test_the_largest_table_goes_first(db):
    export = Export()
    export_tables(db.connect, ["tiny", "middle", "large"], export, readers=1)
    assert export.opened == ["large", "middle", "tiny"]


def test_a_reader_that_fails_stops_the_others(db):
    both_are_reading = threading.Barrier(2, timeout=10)

    class Slow(io.BytesIO):
        def write(self, data):
            time.sleep(0.005)  # 900 rows would take seconds
            return super().write(data)

    class Watched(Export):
        @contextmanager
        def __call__(self, table):
            with super().__call__(table):
                both_are_reading.wait()
                if table == "middle":
                    raise OSError("disk full")
                yield Slow()

    export = Watched()
    with pytest.raises(OSError, match="disk full"):
        export_tables(db.connect, ["large", "middle", "tiny", "empty"], export, readers=2)
    assert sorted(export.opened) == ["large", "middle"]  # nothing new was started
    assert sorted(export.failed) == ["large", "middle"]  # and both sinks know
    assert db.none_left()


def test_a_connection_that_cannot_be_opened_is_reported(db):
    calls = []

    def connect():
        calls.append(None)
        if len(calls) > 1:
            raise ConnectionError("too many connections")
        return db.connect()

    with pytest.raises(ConnectionError, match="too many"):
        export_tables(connect, list(TABLES), Export(), readers=2)
    assert db.none_left()


def test_an_unknown_table_is_reported_before_anything_is_written(db):
    export = Export()
    with pytest.raises(psycopg.errors.UndefinedTable):
        export_tables(db.connect, ["large", "missing"], export)
    assert export.opened == []


def test_names_are_quoted_and_can_have_a_schema(db):
    with db.connect() as connection:
        connection.execute('CREATE TABLE "Odd ""name; --" AS SELECT 5 AS id')
    names = [f"{db.name}.large", 'Odd "name; --']
    assert export_tables(db.connect, names, Export()) == {names[0]: 900, names[1]: 1}


def test_arguments():
    def connect():
        raise AssertionError("no connection is needed for this")

    assert export_tables(connect, [], Export()) == {}
    with pytest.raises(ValueError, match="readers"):
        export_tables(connect, ["a"], Export(), readers=0)
    with pytest.raises(ValueError, match="twice"):
        export_tables(connect, ["a", "b", "a"], Export())
