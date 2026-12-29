import random
import time

import pytest

psycopg = pytest.importorskip("psycopg")

from psycopg.types.enum import EnumInfo, register_enum  # noqa: E402

from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.binary_results import UnreadableColumns, baseline, fetch_binary  # noqa: E402
from velopt.database.binary_results.relay import counted  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

# Every one is read by psycopg in both formats, and must give the same object.
READABLE = [
    "1::int2", "-2147483648", "9223372036854775807::int8", "1.5::float4", "-2.25::float8",
    "12.340::numeric", "'NaN'::numeric", "'Infinity'::numeric", "false", "''::bytea",
    "'\\x00ff'::bytea", "'héllo'::text", "'x'::varchar(3)", "'x'::char(3)", "'n'::name",
    "'2020-01-02'::date", "'10:11:12.5'::time", "'10:11:12+03'::timetz",
    "'2020-01-02 10:11'::timestamp", "'2020-01-02 10:11+03'::timestamptz",
    "'1 mon 2 days 3 sec'::interval", "'12345678-1234-1234-1234-123456789012'::uuid",
    "'{\"a\": [1, null]}'::json", "'{\"a\": [1, null]}'::jsonb", "'127.0.0.1'::inet",
    "'10.0.0.0/8'::cidr", "int4range(1, 5)", "int4multirange(int4range(1, 5))", "7::oid",
    "ARRAY[1, NULL, 3]", "'{{1,2},{3,4}}'::int[]", "'{}'::text[]", "ARRAY['\\x01'::bytea, NULL]",
]  # fmt: skip
UNREADABLE = [
    "'12.3'::money", "B'101'", "'08:00:2b:01:02:03'::macaddr", "'(1,2)'::point", "'<a/>'::xml",
    "'aa'::tsvector", "'pg_class'::regclass", "'0/0'::pg_lsn", "'sad'::mood", "ARRAY['sad'::mood]",
    "ARRAY[5::positive]", "ROW(1, 'a')::pair", "ROW(1, 'x')", "ARRAY[ROW(1)]",
]  # fmt: skip


@pytest.fixture(scope="module")
def place():
    with scratch() as place:
        with place.connect() as connection:
            connection.execute("CREATE TYPE mood AS ENUM ('sad', 'glad')")
            connection.execute("CREATE TYPE pair AS (n int, t text)")
            connection.execute("CREATE DOMAIN positive AS int CHECK (value > 0)")
        yield place


@pytest.fixture
def session(place):
    with place.connect() as connection:
        yield connection


def described(rows):
    return [[(type(value), str(value)) for value in row] for row in rows]


@pytest.mark.parametrize("value", [*READABLE, "5::positive"])
def test_a_readable_type_gives_the_same_value(session, value):
    query = f"SELECT {value} AS v, NULL::int AS nothing"
    assert described(fetch_binary(session, query)) == described(
        baseline.fetch_binary(session, query)
    )


@pytest.mark.parametrize("value", UNREADABLE)
def test_an_unreadable_type_is_refused_and_named(session, value):
    with pytest.raises(UnreadableColumns, match="bad") as refused:
        fetch_binary(session, f"SELECT 1 AS good, {value} AS bad")
    assert [name for name, _ in refused.value.columns] == ["bad"]
    assert session.execute("SELECT 1").fetchone() == (1,)


def test_a_type_without_a_binary_form_is_an_error_of_the_server(session):
    with pytest.raises(psycopg.errors.UndefinedFunction, match="binary"):
        fetch_binary(session, "SELECT '{}'::aclitem[]")


def test_a_registered_enum_can_be_read(session):
    info = EnumInfo.fetch(session, "mood")
    register_enum(info, session)
    assert fetch_binary(session, "SELECT 'glad'::mood")[0][0].name == "glad"


def test_random_bytes_and_parameters(session):
    pick = random.Random(5)
    values = [pick.randbytes(pick.choice((0, 1, 255, 70_000))) for _ in range(12)]
    query = (
        "SELECT v, n FROM unnest(%s::bytea[]) WITH ORDINALITY AS t(v, n) WHERE n > %s ORDER BY n"
    )
    expected = [(value, number) for number, value in enumerate(values, 1) if number > 2]
    assert fetch_binary(session, query, (values, 2)) == expected
    assert baseline.fetch_binary(session, query, (values, 2)) == expected


def test_statements_without_rows(session):
    assert fetch_binary(session, "CREATE TEMP TABLE t (id int)") == []
    assert fetch_binary(session, "SELECT id FROM t") == []


def test_the_server_sends_half_as_much(place):
    size = 200_000
    with counted(place.dsn) as relay, psycopg.connect(relay.dsn, autocommit=True) as connection:
        received = []
        for fetch in (baseline.fetch_binary, fetch_binary):
            before = relay.received
            rows = fetch(connection, "SELECT decode(repeat('ab', %s), 'hex')", (size,))
            received.append(relay.received - before)
            assert rows == [(b"\xab" * size,)]
    text, binary = received
    assert 2 * size < text < 2 * size + 200 and size < binary < size + 200


def test_the_relay_ends_at_once_with_and_without_connections(place):
    began = time.monotonic()
    for connections in (0, 2):
        with counted(place.dsn) as relay:
            for _ in range(connections):
                psycopg.connect(relay.dsn).close()
    assert time.monotonic() - began < 20  # its patience with a thread that hangs is a minute
