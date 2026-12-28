import contextlib

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import Piped, TablesDiffer, pipe_table  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.copy_pipe import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

VALUES = {
    "smallint": ["-32768", "32767"],
    "bigint": ["-9223372036854775808", "0"],
    "numeric": ["NaN", "0.000000000000000000001", "-1e40"],
    "numeric(6,2)": ["1234.50", "-0.01"],
    "real": ["1.1", "Infinity"],
    "float8": ["-0", "5e-324", "NaN"],
    "boolean": ["true", "false"],
    "text": ["", "ğ 漢字 🙂", "a\tb\nc\\N"],
    "varchar(10)": ["ten chars!", " "],
    "char(4)": ["ab", ""],
    "bytea": ["\\x00ff0a", "\\x"],
    "date": ["infinity", "0044-03-15 BC", "9999-12-31"],
    "timestamp": ["-infinity", "2024-02-29 23:59:59.999999"],
    "timestamptz": ["2024-01-01 00:00:00+05:45", "infinity"],
    "interval": ["1 year -2 days 03:04:05.6", "0"],
    "jsonb": ['{"a": [1, null, "x"]}', "null"],
    "json": ['{"b":1,  "a":2}', "[]"],
    "uuid": ["00000000-0000-0000-0000-000000000000", "ffffffff-ffff-ffff-ffff-ffffffffffff"],
    "inet": ["10.0.0.1/8", "::1"],
    "text[]": ['{a,NULL,"b,c"}', "{}"],
    "int4range": ["[1,5)", "empty"],
}


@pytest.fixture
def sides():
    with scratch() as here, scratch() as there:
        with here.connect() as source, there.connect() as target:
            yield source, target
        assert here.none_left() and there.none_left()


def on_both(sides, query):
    for connection in sides:
        connection.execute(query)


def content(connection, table="item"):
    query = f"SELECT {table}::text FROM {table} ORDER BY 1"
    return [row for (row,) in connection.execute(query).fetchall()]


def usable(*connections):
    idle = psycopg.pq.TransactionStatus.IDLE
    return all(
        connection.info.transaction_status == idle
        and connection.execute("SELECT 1").fetchone() == (1,)
        for connection in connections
    )


@pytest.mark.parametrize("block_bytes", [1, 100, 1 << 17])
def test_every_type_arrives_as_it_was(sides, block_bytes):
    source, target = sides
    names = [f"c{number}" for number in range(len(VALUES))]
    columns = ", ".join(f"{name} {kind}" for name, kind in zip(names, VALUES, strict=True))
    on_both(sides, f"CREATE TABLE item (id integer, {columns})")
    for number in range(4):  # the last row is all NULL
        row = [values[number] if number < len(values) else None for values in VALUES.values()]
        marks = ", ".join(f"%s::text::{kind}" for kind in VALUES)
        source.execute(f"INSERT INTO item VALUES ({number}, {marks})", row)
    piped = pipe_table(source, target, "item", block_bytes=block_bytes)
    assert piped.rows == 4 and piped.bytes > 200
    assert content(target) == content(source) and len(content(target)) == 4
    assert usable(source, target)


def test_it_equals_select_and_insert_and_keeps_what_was_there(sides):
    source, target = sides
    on_both(sides, "CREATE TABLE item (id integer PRIMARY KEY, name text)")
    on_both(sides, "CREATE TABLE usual (id integer PRIMARY KEY, name text)")
    fill = "INSERT INTO {} SELECT n, 'name ' || n FROM generate_series(1, 3000) n"
    source.execute(fill.format("item"))
    source.execute(fill.format("usual"))
    target.execute("INSERT INTO item VALUES (-1, 'old')")
    assert pipe_table(source, target, "item").rows == 3000
    assert baseline.select_and_insert(source, target, "usual", ["id", "name"]) == 3000
    assert content(target) == sorted([*content(target, "usual"), "(-1,old)"])


def test_empty_tables(sides):
    on_both(sides, "CREATE TABLE item (id integer)")
    assert pipe_table(*sides, "item").rows == 0
    assert content(sides[1]) == []


def test_columns_go_by_name_and_generated_ones_are_computed_there(sides):
    source, target = sides
    source.execute(
        "CREATE TABLE item (id integer GENERATED ALWAYS AS IDENTITY, gone text, a integer, b text,"
        " twice integer GENERATED ALWAYS AS (a * 2) STORED)"
    )
    source.execute("ALTER TABLE item DROP COLUMN gone")
    target.execute(
        'CREATE TABLE "Other ""one" (b text, twice integer GENERATED ALWAYS AS (a * 20) STORED,'
        " a integer, id integer GENERATED ALWAYS AS IDENTITY)"
    )
    source.execute("INSERT INTO item (a, b) VALUES (1, 'x'), (2, 'y')")
    assert pipe_table(source, target, "item", target_table='Other "one').rows == 2
    rows = target.execute('SELECT id, a, b, twice FROM "Other ""one" ORDER BY id').fetchall()
    assert rows == [(1, 1, "x", 20), (2, 2, "y", 40)]


def test_chosen_columns_and_names_with_a_schema(sides):
    source, target = sides
    source.execute("CREATE TABLE item (id integer, secret text)")
    target.execute("CREATE TABLE item (id integer, note text DEFAULT 'd')")
    source.execute("INSERT INTO item VALUES (1, 's')")
    names = [side.execute("SELECT current_schema()").fetchone()[0] for side in sides]
    piped = pipe_table(
        *(source, target, f"{names[0]}.item"), target_table=f"{names[1]}.item", columns=["id"]
    )
    assert piped.rows == 1 and content(target) == ["(1,d)"]


@pytest.mark.parametrize(
    ("here", "there", "reason"),
    [
        ("id integer, a text", "id integer", "the target has no column a"),
        ("id integer", "id integer, a text", "only the target has a"),
        ("id integer", "id bigint", "id is int4 here and int8 there"),
        ("id varchar(5)", "id varchar(6)", "another size"),
        ("id numeric(5,2)", "id numeric(5,3)", "another size"),
        ("id integer, a integer", "id integer, a integer GENERATED ALWAYS AS (id) STORED", "a"),
        ("", "", "columns to copy"),
    ],
)
def test_tables_that_do_not_fit_are_refused_before_anything_is_sent(sides, here, there, reason):
    source, target = sides
    source.execute(f"CREATE TABLE item ({here})")
    target.execute(f"CREATE TABLE item ({there})")
    with pytest.raises(TablesDiffer, match=reason):
        pipe_table(source, target, "item")
    assert usable(source, target)


def test_an_error_there_ends_both_and_leaves_the_target_as_it_was(sides):
    source, target = sides
    on_both(sides, "CREATE TABLE item (id integer PRIMARY KEY, name text)")
    source.execute("INSERT INTO item SELECT n, 'x' FROM generate_series(1, 5000) n")
    target.execute("INSERT INTO item VALUES (4999, 'mine')")
    with pytest.raises(psycopg.errors.UniqueViolation):
        pipe_table(source, target, "item")
    assert content(target) == ["(4999,mine)"] and usable(source, target)


def test_an_error_here_ends_both_and_leaves_the_target_as_it_was(sides):
    source, target = sides
    source.execute(
        "CREATE VIEW item AS SELECT n AS id, 1 / (5000 - n) AS x FROM generate_series(1, 5000) n"
    )
    target.execute("CREATE TABLE item (id integer, x integer)")
    with pytest.raises(psycopg.errors.DivisionByZero):
        pipe_table(source, target, "item", block_bytes=1000)
    assert content(target) == [] and usable(source, target)


def test_a_cut_source_leaves_the_target_as_it_was(sides):
    source, target = sides
    on_both(sides, "CREATE TABLE item (id integer, name text)")
    source.execute("INSERT INTO item SELECT n, repeat('x', 1000) FROM generate_series(1, 3000) n")

    def cut():
        target_free.execute("SELECT pg_terminate_backend(%s, 5000)", (source.info.backend_pid,))

    with scratch() as place, place.connect() as target_free:
        source.cursor_factory = interrupted_by(cut, after=1)
        with pytest.raises(psycopg.OperationalError):
            pipe_table(source, target, "item", block_bytes=1000)
    assert content(target) == [] and usable(target)


def interrupted_by(action, *, after):
    """A cursor that calls ``action`` once some pieces of its COPY were read."""

    class Watched:
        def __init__(self, copy):
            self._copy = copy

        def __iter__(self):
            for number, piece in enumerate(self._copy):
                if number == after:
                    action()
                yield piece

    class Cursor(psycopg.Cursor):
        @contextlib.contextmanager
        def copy(self, *arguments, **options):
            with super().copy(*arguments, **options) as copy:
                yield Watched(copy)

    return Cursor


def test_rows_written_during_the_copy_are_not_in_it(sides):
    source, target = sides
    on_both(sides, "CREATE TABLE item (id integer)")
    source.execute("INSERT INTO item SELECT generate_series(1, 20000)")
    table = source.execute("SELECT current_schema() || '.item'").fetchone()[0]
    with scratch() as place, place.connect() as writer:

        def write():
            writer.execute(f"DELETE FROM {table} WHERE id > 100; INSERT INTO {table} VALUES (-1)")

        source.cursor_factory = interrupted_by(write, after=5)
        assert pipe_table(source, target, "item").rows == 20000
    total = "SELECT count(*), min(id), max(id) FROM item"
    assert target.execute(total).fetchone() == (20000, 1, 20000)


def test_rows_that_a_trigger_drops_are_noticed(sides):
    source, target = sides
    on_both(sides, "CREATE TABLE item (id integer)")
    source.execute("INSERT INTO item VALUES (1), (2), (3)")
    target.execute(
        "CREATE FUNCTION pick() RETURNS trigger LANGUAGE plpgsql AS"
        " $$ BEGIN RETURN CASE WHEN NEW.id <> 2 THEN NEW END; END $$"
    )
    target.execute("CREATE TRIGGER pick BEFORE INSERT ON item FOR EACH ROW EXECUTE FUNCTION pick()")
    with pytest.raises(TablesDiffer, match="3 rows were read, 2 were written"):
        pipe_table(source, target, "item")
    assert content(target) == [] and usable(source, target)


def test_a_transaction_around_it_keeps_control(sides):
    source, target = sides
    on_both(sides, "CREATE TABLE item (id integer PRIMARY KEY)")
    source.execute("INSERT INTO item VALUES (1), (2)")
    with target.transaction(force_rollback=True):
        target.execute("INSERT INTO item VALUES (1)")
        with pytest.raises(psycopg.errors.UniqueViolation):
            pipe_table(source, target, "item")
        target.execute("DELETE FROM item")
        assert pipe_table(source, target, "item").rows == 2
    assert content(target) == []


def test_misuse(sides):
    source, target = sides
    on_both(sides, "CREATE TABLE item (id integer)")
    with pytest.raises(ValueError, match="two connections"):
        pipe_table(source, source, "item")
    with pytest.raises(ValueError, match="block_bytes"):
        pipe_table(source, target, "item", block_bytes=0)
    with pytest.raises(psycopg.errors.UndefinedTable):
        pipe_table(source, target, "missing")
    with pytest.raises(TablesDiffer, match="each of them once"):
        pipe_table(source, target, "item", columns=["id", "id"])
    target.execute("SET client_encoding = 'LATIN1'")
    with pytest.raises(TablesDiffer, match="UTF8 and LATIN1"):
        pipe_table(source, target, "item")
    assert isinstance(Piped(1, 2).rows, int) and usable(source, target)
