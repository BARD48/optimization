import datetime as dt
import decimal
import random
import tracemalloc
import uuid

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import copy_rows  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.bulk_copy import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

TYPES = {
    "a": "smallint",
    "b": "integer",
    "c": "bigint",
    "d": "float8",
    "e": "real",
    "f": "text",
    "g": "varchar(40)",
    "h": "boolean",
    "i": "bytea",
    "j": "uuid",
    "k": "date",
    "l": "time",
    "m": "timestamp",
    "n": "timestamptz",
}
TEXTS = ["", " ", "\\N", "\\.", "a\tb\nc\r", 'quote " and \\ slash', "ğüşiöç ñ 漢字 🙂", "NULL"]


@pytest.fixture
def connection():
    with scratch() as place:
        with place.connect() as opened:
            yield opened
        assert place.none_left()


def hard_rows(count):
    pick = random.Random(count)

    def row():
        zone = dt.timezone(dt.timedelta(minutes=pick.randrange(-700, 700)))
        moment = dt.datetime(1960, 1, 1) + dt.timedelta(microseconds=pick.randrange(10**16))
        values = [
            pick.randrange(-(2**15), 2**15),
            pick.choice([2**31 - 1, -(2**31), 0]),
            pick.choice([2**63 - 1, -(2**63), 5]),
            pick.choice([0.1, -0.0, 1e308, float("inf"), float("nan"), 5e-324]),
            pick.choice([0.5, -1.25, float("-inf")]),
            pick.choice(TEXTS),
            pick.choice(TEXTS),
            pick.random() < 0.5,
            pick.randbytes(pick.randrange(20)),
            uuid.UUID(int=pick.getrandbits(128)),
            pick.choice([dt.date(1, 1, 1), dt.date.max, dt.date(2024, 2, 29)]),
            pick.choice([dt.time(0), dt.time(23, 59, 59, 999999)]),
            moment,
            moment.replace(tzinfo=zone),
        ]
        return [None if pick.random() < 0.1 else value for value in values]

    return [row() for _ in range(count)]


def make(connection, name, types=TYPES):
    columns = ", ".join(f"{column} {kind}" for column, kind in types.items())
    connection.execute(
        f"CREATE TABLE {name} (place integer GENERATED ALWAYS AS IDENTITY, {columns})"
    )


def stored(connection, name):
    return connection.execute(f"SELECT {name}::text FROM {name} ORDER BY place").fetchall()


@pytest.mark.parametrize("count", [0, 1, 300])
def test_the_table_is_the_same_as_with_insert(connection, count):
    rows = hard_rows(count)
    for name in ("usual", "as_text", "as_binary", "chosen"):
        make(connection, name)
    assert baseline.insert_rows(connection, "usual", list(TYPES), rows) == count
    assert copy_rows(connection, "as_text", list(TYPES), rows, binary=False) == count
    assert copy_rows(connection, "as_binary", list(TYPES), rows, binary=True) == count
    assert copy_rows(connection, "chosen", list(TYPES), rows) == count
    usual = stored(connection, "usual")
    assert len(usual) == count
    for name in ("as_text", "as_binary", "chosen"):
        assert stored(connection, name) == usual


def test_a_type_the_driver_cannot_be_sure_of_goes_as_text(connection):
    make(connection, "price", {"amount": "numeric", "tags": "text[]", "extra": "jsonb"})
    rows = [(decimal.Decimal("12.3400"), ["a", 'b"'], '{"k": 1}'), (7, [], "null"), (None,) * 3]
    assert copy_rows(connection, "price", ["amount", "tags", "extra"], rows) == 3
    assert connection.execute("SELECT amount::text, tags FROM price ORDER BY place").fetchall() == [
        ("12.3400", ["a", 'b"']),
        ("7", []),
        (None, None),
    ]


def test_binary_refuses_what_text_converts_and_never_stores_something_else(connection):
    make(connection, "item", {"n": "bigint", "at": "timestamptz"})
    now = dt.datetime(2024, 5, 6, tzinfo=dt.UTC)
    for wrong in (("12", now), (1.5, now), (1, now.replace(tzinfo=None))):
        with pytest.raises(TypeError) as caught:
            copy_rows(connection, "item", ["n", "at"], [(1, now), wrong])
        assert "row 1" in caught.value.__notes__[0]
    assert stored(connection, "item") == []
    assert copy_rows(connection, "item", ["n", "at"], [("12", "2024-05-06 00:00Z")], binary=False)
    assert connection.execute("SELECT n, at FROM item").fetchall() == [(12, now)]


@pytest.mark.parametrize("binary", [True, False])
def test_an_error_at_the_last_row_leaves_nothing(connection, binary):
    connection.execute("CREATE TABLE item (id bigint PRIMARY KEY)")
    copy_rows(connection, "item", ["id"], [(1,)], binary=binary)

    def broken():
        yield from ((n,) for n in range(2, 5000))
        raise OSError("the file ended early")

    with pytest.raises(OSError, match="ended early") as caught:
        copy_rows(connection, "item", ["id"], broken(), binary=binary)
    assert "row 4998" in caught.value.__notes__[0]
    with pytest.raises(psycopg.errors.UniqueViolation):
        copy_rows(connection, "item", ["id"], ((n,) for n in (7, 8, 7)), binary=binary)
    with pytest.raises(ValueError, match="2 values for 1 columns"):
        copy_rows(connection, "item", ["id"], [(5,), (6, 6)], binary=binary)
    assert connection.execute("SELECT id FROM item").fetchall() == [(1,)]


def test_a_transaction_around_it_survives_an_error_and_can_still_roll_back(connection):
    connection.execute("CREATE TABLE item (id bigint PRIMARY KEY)")
    with connection.transaction(force_rollback=True):
        connection.execute("INSERT INTO item VALUES (1)")
        with pytest.raises(psycopg.errors.UniqueViolation):
            copy_rows(connection, "item", ["id"], [(2,), (1,)])
        assert copy_rows(connection, "item", ["id"], [(3,)]) == 1
        assert connection.execute("SELECT id FROM item ORDER BY id").fetchall() == [(1,), (3,)]
    assert connection.execute("SELECT count(*) FROM item").fetchone() == (0,)


def test_memory_does_not_grow_with_the_number_of_rows(connection):
    connection.execute("CREATE TABLE item (id bigint, note text)")
    peaks = []
    for count in (2_000, 20_000):
        tracemalloc.start()
        copy_rows(connection, "item", ["id", "note"], ((n, "x" * 200) for n in range(count)))
        peaks.append(tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    assert peaks[1] < peaks[0] + 200_000  # the rows are four million bytes


def test_names_are_quoted_and_other_columns_get_their_defaults(connection):
    connection.execute(
        'CREATE TABLE "Odd ""name" (id serial, "sel ect" text, kind text DEFAULT \'d\')'
    )
    assert copy_rows(connection, 'Odd "name', ["sel ect"], [("x",)]) == 1
    assert connection.execute('SELECT * FROM "Odd ""name"').fetchall() == [(1, "x", "d")]
    schema = connection.execute("SELECT current_schema()").fetchone()[0]
    assert copy_rows(connection, f'{schema}.Odd "name', ["sel ect"], [("y",)]) == 1


def test_wrong_descriptions_are_refused(connection):
    connection.execute("CREATE TABLE item (id bigint, gone text)")
    connection.execute("ALTER TABLE item DROP COLUMN gone")
    for columns, reason in (([], "different names"), (["id", "id"], "different names")):
        with pytest.raises(ValueError, match=reason):
            copy_rows(connection, "item", columns, [])
    with pytest.raises(ValueError, match="no column gone, x"):
        copy_rows(connection, "item", ["id", "gone", "x"], [])
    with pytest.raises(psycopg.errors.UndefinedTable):
        copy_rows(connection, "nothing", ["id"], [])
