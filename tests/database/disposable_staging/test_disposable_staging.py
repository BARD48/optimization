import random
import threading

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import StagedLoad, load_through_staging  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.disposable_staging import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

COLUMNS = ("id", "name")
STAGING = (
    "SELECT relname, relpersistence::text FROM pg_class"
    " WHERE relnamespace = current_schema()::regnamespace AND relkind = 'r' AND relname <> 'item'"
)


@pytest.fixture
def db():
    with scratch() as db:
        with db.connect() as connection:
            connection.execute("CREATE TABLE item (id integer PRIMARY KEY, name text NOT NULL)")
        yield db
        assert db.none_left()


@pytest.fixture
def connection(db):
    with db.connect() as connection:
        yield connection


def content(connection, table="item"):
    return connection.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()


def rows(numbers):
    return [(n, f"name {n}") for n in numbers]


def load(connection, data, **options):
    return load_through_staging(connection, "item", COLUMNS, data, key=["id"], **options)


@pytest.mark.parametrize("seed", range(4))
def test_random_rows_against_the_baseline(connection, seed):
    pick = random.Random(seed)
    connection.execute("CREATE TABLE usual (id integer PRIMARY KEY, name text)")
    before = rows(pick.sample(range(3000), 300))
    for table in ("item", "usual"):
        connection.cursor().executemany(f"INSERT INTO {table} VALUES (%s, %s)", before)
    data = [(n, f"new {n}") for n in pick.sample(range(3000), pick.choice([0, 1, 2000]))]
    added = baseline.insert_rows(connection, "usual", COLUMNS, data, key=["id"])
    done = load(connection, data, batch_pages=pick.choice([1, 3, 500]))
    assert content(connection) == content(connection, "usual")
    assert (done.loaded, done.leftovers) == (len(data), 0)
    assert done.added == len(content(connection)) - 300 and (added == done.added or not data)
    assert [name for name, _ in connection.execute(STAGING).fetchall()] == ["usual"]


def test_batches_are_as_large_as_asked(connection):
    done = load(connection, rows(range(1000)), batch_pages=2)
    pages = 1000 // 150  # a page of 8 kB holds fewer than 226 rows of this kind
    assert done.batches >= pages // 2 and done.added == 1000
    assert load(connection, rows(range(1000))) == StagedLoad(1000, 0, 1, 0)


def test_keys_that_come_twice_and_rows_that_exist(connection):
    connection.execute("INSERT INTO item VALUES (1, 'old')")
    done = load(connection, [(1, "new"), (2, "a"), (2, "b"), (3, "c")])
    assert (done.loaded, done.added) == (4, 2)
    stored = content(connection)
    assert [row[0] for row in stored] == [1, 2, 3]
    assert stored[0][1] == "old" and stored[1][1] in {"a", "b"}


def test_the_live_table_is_untouched_until_all_rows_are_loaded(db, connection):
    seen = []

    def source(other):
        for n in range(3000):
            if n == 2500:
                seen.extend(other.execute(STAGING).fetchall())
                seen.append(other.execute("SELECT count(*) FROM item").fetchone()[0])
            yield n, "x" * 100

    with db.connect() as other:
        assert load(connection, source(other)).added == 3000
        (name, kind), count = seen
        assert name.startswith("velopt_staging_") and kind == "u" and count == 0
        assert other.execute(STAGING).fetchall() == []
        durable = "SELECT relpersistence::text FROM pg_class WHERE oid = 'item'::regclass"
        assert other.execute(durable).fetchone() == ("p",)


def test_an_error_in_the_source_leaves_nothing(connection):
    def source():
        yield 1, "a"
        raise RuntimeError("source")

    with pytest.raises(RuntimeError, match="source"):
        load(connection, source())
    assert content(connection) == [] and connection.execute(STAGING).fetchall() == []
    assert load(connection, rows([1])).leftovers == 0


@pytest.mark.parametrize("bad", [("no number", "a"), (1,), (1, "a", "b")])
def test_a_bad_row_leaves_nothing(connection, bad):
    with pytest.raises(psycopg.DataError):
        load(connection, [(1, "a"), bad])
    assert content(connection) == [] and connection.execute(STAGING).fetchall() == []


def test_after_an_error_in_the_middle_only_the_rest_is_added(connection):
    connection.execute("ALTER TABLE item ADD CONSTRAINT small CHECK (id < 900)")
    with pytest.raises(psycopg.errors.CheckViolation):
        load(connection, rows(range(1000)), batch_pages=1)
    stored = len(content(connection))
    assert 0 < stored < 900 and connection.execute(STAGING).fetchall() == []
    connection.execute("ALTER TABLE item DROP CONSTRAINT small")
    assert load(connection, rows(range(1000))).added == 1000 - stored
    assert content(connection) == rows(range(1000))


def test_the_next_run_removes_what_a_cut_connection_left(db, connection):
    def source(pid):
        for n in range(20_000):
            if n == 10_000:
                connection.execute("SELECT pg_terminate_backend(%s, 5000)", (pid,))
            yield n, "x" * 200

    with db.connect() as victim, pytest.raises(psycopg.OperationalError):
        load(victim, source(victim.info.backend_pid))
    assert len(connection.execute(STAGING).fetchall()) == 1 and content(connection) == []
    done = load(connection, rows(range(10)))
    assert (done.added, done.leftovers) == (10, 1)
    assert connection.execute(STAGING).fetchall() == []


def test_a_run_leaves_the_table_of_another_alone(db, connection):
    inner = []

    def source(other):
        yield 1, "outer"
        inner.append(load(other, [(1, "inner"), (2, "inner")]))
        yield 3, "outer"

    with db.connect() as other:
        done = load(connection, source(other))
    assert inner == [StagedLoad(2, 2, 1, 0)] and (done.loaded, done.added) == (2, 1)
    assert content(connection) == [(1, "inner"), (2, "inner"), (3, "outer")]


def test_other_tables_are_never_removed(connection):
    connection.execute("CREATE UNLOGGED TABLE velopt_other (id integer)")
    connection.execute("CREATE TABLE velopt_staging_logged (id integer)")
    assert load(connection, rows([1])).leftovers == 0
    assert len(connection.execute(STAGING).fetchall()) == 2


def test_runs_at_the_same_time_in_opposite_orders(db):
    errors, added = [], []

    def work(numbers):
        try:
            with db.connect() as connection:
                added.append(load(connection, rows(numbers), batch_pages=1).added)
        except Exception as error:
            errors.append(error)

    orders = [range(2000), range(1999, -1, -1), random.Random(1).sample(range(2000), 2000)]
    threads = [threading.Thread(target=work, args=(order,)) for order in orders]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert errors == [] and sum(added) == 2000
    with db.connect() as connection:
        assert content(connection) == rows(range(2000))
        assert connection.execute(STAGING).fetchall() == []


def test_a_wrong_key_or_column_shows_before_the_load(connection):
    def never():
        raise AssertionError("rows were read")
        yield

    with pytest.raises(psycopg.errors.InvalidColumnReference):
        load_through_staging(connection, "item", COLUMNS, never(), key=["name"])
    with pytest.raises(psycopg.errors.UndefinedColumn):
        load_through_staging(connection, "item", ["id", "nmae"], never(), key=["id"])
    with pytest.raises(psycopg.errors.UndefinedTable):
        load_through_staging(connection, "itme", COLUMNS, never(), key=["id"])
    assert connection.execute(STAGING).fetchall() == []


def test_names_with_a_schema_and_with_odd_letters(db, connection):
    connection.execute('CREATE TABLE "Odd ""name" ("a b" integer, "c%" text, UNIQUE ("a b", "c%"))')
    done = load_through_staging(
        *(connection, f'{db.name}.Odd "name', ["c%", "a b"], [("x", 1), ("x", 1), ("y", 1)]),
        key=["a b", "c%"],
    )
    assert (done.loaded, done.added) == (3, 2)


def test_misuse(db, connection):
    for bad in ({"columns": []}, {"key": []}, {"batch_pages": 0}):
        options = {"columns": COLUMNS, "rows": [], "key": ["id"], **bad}
        with pytest.raises(ValueError, match="must"):
            load_through_staging(connection, "item", **options)
    with connection.transaction(), pytest.raises(ValueError, match="outside a transaction"):
        load(connection, [])
    with db.connect(autocommit=False) as other, pytest.raises(ValueError, match="autocommit"):
        load(other, [])
