import pytest

psycopg = pytest.importorskip("psycopg")

from experiments.database.out_of_line_values import (  # noqa: E402
    Storage,
    baseline,
    read_storage,
    store_apart,
)
from velopt.database._postgres import scratch, unavailable  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

# How many words a text has, and what the server does with it by default.
SHORT, MIDDLE, LONG = 100, 300, 3000


@pytest.fixture
def connection():
    with scratch() as db:
        with db.connect() as connection:
            connection.execute("CREATE TABLE doc (id integer, body text)")
            yield connection
        assert db.none_left()


def fill(connection, words, rows=20):
    connection.execute(
        "INSERT INTO doc SELECT n, (SELECT string_agg('word' || (n * i) %% 997, ' ')"
        " FROM generate_series(1, %s::int) i) FROM generate_series(1, %s::int) n",
        (words, rows),
    )


def bytes_of(connection):
    """Bytes in the table itself, and in the second one for long values."""
    return connection.execute(
        "SELECT pg_relation_size(oid), pg_relation_size(reltoastrelid) FROM pg_class"
        " WHERE oid = 'doc'::regclass"
    ).fetchone()


def content(connection):
    return connection.execute("SELECT * FROM doc ORDER BY id").fetchall()


def apply(connection, way):
    if way == "default":
        baseline.store_as_the_server_likes(connection, "doc", "body")
    else:
        store_apart(connection, "doc", "body", compressed=way == "compressed")


def test_the_setting_is_read_back(connection):
    assert read_storage(connection, "doc", "body") == Storage("extended", None)
    assert store_apart(connection, "doc", "body") == Storage("external", None)
    assert store_apart(connection, "doc", "body", compressed=True) == Storage("extended", 128)
    assert store_apart(connection, "doc", "body") == Storage("external", None)
    baseline.store_as_the_server_likes(connection, "doc", "body")
    assert read_storage(connection, "doc", "body") == Storage("extended", None)


@pytest.mark.parametrize(
    ("words", "way", "apart"),
    [
        *[(SHORT, way, False) for way in ("default", "external", "compressed")],
        (MIDDLE, "default", False),
        (MIDDLE, "external", True),
        (MIDDLE, "compressed", True),
        *[(LONG, way, True) for way in ("default", "external", "compressed")],
    ],
)
def test_where_values_end_up(connection, words, way, apart):
    apply(connection, way)
    fill(connection, words)
    own, second = bytes_of(connection)
    assert (second > 0) == apart
    assert own <= 8192 if apart else own >= 2 * 8192


def test_the_values_are_the_same_in_every_way(connection):
    seen = []
    for way in ("default", "external", "compressed"):
        connection.execute("TRUNCATE doc")
        apply(connection, way)
        for words in (SHORT, MIDDLE, LONG):
            fill(connection, words, rows=3)
        connection.execute("INSERT INTO doc VALUES (99, NULL), (99, '')")
        rows = connection.execute("SELECT * FROM doc ORDER BY id, length(body)").fetchall()
        seen.append(rows)
    assert seen[0] == seen[1] == seen[2] and len(seen[0]) == 11


def test_uncompressed_values_take_more_room(connection):
    sizes = {}
    for way in ("external", "compressed"):
        connection.execute("TRUNCATE doc")
        apply(connection, way)
        fill(connection, LONG)
        sizes[way] = bytes_of(connection)[1]
    assert sizes["external"] > sizes["compressed"] * 1.3


def test_rows_that_exist_stay_where_they_are(connection):
    fill(connection, MIDDLE)
    before, rows = bytes_of(connection), content(connection)
    store_apart(connection, "doc", "body")
    connection.execute("UPDATE doc SET body = body")
    assert bytes_of(connection)[1] == before[1] == 0
    connection.execute("UPDATE doc SET body = body || ''")  # now the value itself is new
    assert bytes_of(connection)[1] > 0
    assert content(connection) == rows


def test_errors(connection):
    with pytest.raises(ValueError, match="no column"):
        read_storage(connection, "doc", "missing")
    with pytest.raises(psycopg.errors.UndefinedColumn):
        store_apart(connection, "doc", "missing")
    with pytest.raises(psycopg.errors.FeatureNotSupported):
        store_apart(connection, "doc", "id")
    assert read_storage(connection, "doc", "body") == Storage("extended", None)
