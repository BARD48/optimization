import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.unpack_once import baseline, unpacked_query, unpacked_rows  # noqa: E402
from velopt.database.unpack_once.example import long_value_pages  # noqa: E402

server = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


def needs_server(test):
    for mark in server:
        test = mark(test)
    return test


ROWS = 40
# Every column of a row is long, short, empty, odd or NULL.
VALUES = """
SELECT n AS id, n % 4 AS part,
  CASE n % 8 WHEN 0 THEN NULL WHEN 1 THEN '{}' WHEN 2 THEN '[3:4]={7,NULL}'
             WHEN 3 THEN '{{1,2},{3,4}}'
             ELSE ARRAY(SELECT (g * 7919 + n) % 100000 FROM generate_series(1, 3000) g) END
    ::int[] AS a,
  CASE n % 8 WHEN 0 THEN NULL WHEN 1 THEN '5' WHEN 2 THEN '"s"' WHEN 3 THEN 'null'
             WHEN 6 THEN '[1,[2]]'
             ELSE (SELECT jsonb_object_agg('k' || g, md5((g * n)::text))
                   FROM generate_series(1, 300) g) END::jsonb AS j,
  CASE n % 8 WHEN 0 THEN NULL WHEN 1 THEN ''
             ELSE (SELECT string_agg(md5((g * n)::text), ' ') FROM generate_series(1, 300) g)
    END AS s,
  CASE n % 8 WHEN 0 THEN NULL WHEN 1 THEN ''::bytea
             ELSE (SELECT string_agg(decode(md5((g * n)::text), 'hex'), ''::bytea)
                   FROM generate_series(1, 600) g) END AS b
FROM generate_series(1, 40) n
"""
COPIES = {"a": "array", "j": "jsonb", "s": "text", "b": "bytea", "v": "tsvector"}


@pytest.fixture(scope="module")
def place():
    with scratch() as place:
        with place.connect() as connection:
            connection.execute("CREATE TABLE doc AS " + VALUES)
            connection.execute("ALTER TABLE doc ADD v tsvector")
            connection.execute(
                "UPDATE doc SET v = setweight(to_tsvector('simple', s), 'B') WHERE id % 8 <> 4"
            )
            connection.execute("CREATE INDEX words ON doc USING gin (v)")
            connection.execute("VACUUM ANALYZE doc")
        yield place


@pytest.fixture
def session(place):
    with place.connect() as connection:
        yield connection


@needs_server
def test_every_kind_gives_the_value_of_its_column(session):
    select = "id, " + ", ".join(
        f"unpacked.{c}::text, pg_typeof(unpacked.{c})::text" for c in COPIES
    )
    plain = session.execute(
        "SELECT id, "
        + ", ".join(f"{c}::text, pg_typeof({c})::text" for c in COPIES)
        + " FROM doc ORDER BY id"
    ).fetchall()
    assert unpacked_rows(session, "doc", select, copies=COPIES, tail="ORDER BY id") == plain
    assert len(plain) == ROWS


@needs_server
def test_conditions_order_and_parameters_as_in_the_baseline(session):
    for part in range(5):
        for word in (None, 7, 7920):
            arguments = {
                "copies": {"a": "array"},
                "where": "part = %(part)s",
                "then": "%(word)s::int IS NULL OR %(word)s = ANY (unpacked.a)",
                "tail": "ORDER BY id DESC LIMIT 5",
                "params": {"part": part, "word": word},
            }
            select = "id, unpacked.a[1], array_length(unpacked.a, 1)"
            assert unpacked_rows(session, "doc", select, **arguments) == baseline.unpacked_rows(
                session, "doc", select, **arguments
            )


def pages(session, run, *arguments, **options):
    before = long_value_pages(session)
    run(*arguments, **options)
    return long_value_pages(session) - before


FOUR = {
    "array": ("a", "{0}[1], {0}[2], {0}[3], {0}[4]"),
    "jsonb": ("j", "{0}->>'k1', {0}->>'k2', {0}->>'k3', {0}->>'k4'"),
    "text": ("s", "reverse({0}), upper({0}), lower({0}), md5({0})"),
    "bytea": ("b", "md5({0}), sha256({0}), get_byte({0} || '', 0), encode({0}, 'hex')"),
    "tsvector": ("v", "ts_rank({0}, 'a'), ts_rank({0}, 'b'), ts_rank({0}, 'c'), strip({0})"),
}


@needs_server
@pytest.mark.parametrize("kind", FOUR)
def test_each_value_is_fetched_once_instead_of_four_times(session, kind):
    column, form = FOUR[kind]
    select = "id, " + form.format(f"unpacked.{column}")
    arguments = (session, "doc", select)
    # Rows 1 and 2 of each eight hold short or odd values; these have long ones everywhere.
    options = {"copies": {column: kind}, "where": "id % 8 IN (5, 7)"}
    plain = pages(session, baseline.unpacked_rows, *arguments, **options)
    copied = pages(session, unpacked_rows, *arguments, **options)
    once = pages(
        session,
        lambda: session.execute(
            f"SELECT md5(({column} || {column})::text) FROM doc WHERE id % 8 IN (5, 7)"
            if kind != "bytea"
            else "SELECT md5(b) FROM doc WHERE id % 8 IN (5, 7)"
        ).fetchall(),
    )
    assert copied > 0 and plain == 4 * copied
    if kind == "bytea":
        assert copied == once


@needs_server
def test_only_rows_that_pass_where_are_unpacked(session):
    def read(where):
        return pages(
            session,
            unpacked_rows,
            session,
            "doc",
            "id, unpacked.a[1]",
            copies={"a": "array"},
            where=where,
            then="unpacked.a[2] IS NOT NULL",
        )

    assert read("id = 5") * 10 == read("id % 8 IN (4, 5, 7) AND id <= 32 AND id <> 4 OR id = 37")


@needs_server
def test_the_forms_that_hand_the_pointer_on(session):
    def read(query):
        return pages(session, lambda: session.execute(query).fetchall())

    wanted = "substr({0}, 9000, 1), upper({0})"
    lateral = "SELECT {} FROM doc, LATERAL (SELECT {} AS u OFFSET 0) l WHERE id % 8 = 5"
    plain = read("SELECT " + wanted.format("s") + " FROM doc WHERE id % 8 = 5")
    for form in ("s", "s::text", "s::varchar"):
        assert read(lateral.format(wanted.format("u"), form)) == plain
    assert read(lateral.format(wanted.format("u"), "s || ''")) * 2 == plain
    materialized = (
        "WITH m AS MATERIALIZED (SELECT {} AS u FROM doc WHERE id % 8 = 5) SELECT "
        + wanted.format("u")
        + " FROM m"
    )
    assert read(materialized.format("s")) == plain
    assert read(materialized.format("s || ''")) * 2 == plain


@needs_server
def test_an_index_still_serves_where(session):
    query = unpacked_query(
        "doc",
        "id, unpacked.v",
        copies={"v": "tsvector"},
        where="doc.v @@ 'abc'::tsquery",
        then="length(unpacked.v) > 0",
    )
    with session.transaction():
        session.execute("SET LOCAL enable_seqscan = off")
        plan = "\n".join(line for (line,) in session.execute("EXPLAIN (COSTS OFF) " + query))
    assert "Bitmap Index Scan on words" in plan


def test_the_query_has_a_barrier_and_a_computed_copy():
    query = unpacked_query("doc", "id", copies={"s": "text"}, where="live", tail="LIMIT 1")
    assert '"doc"."s" || \'\' AS "s" OFFSET 0' in query
    assert query.endswith("WHERE (live) AND (true) LIMIT 1")


@pytest.mark.parametrize(
    ("table", "copies", "message"),
    [
        ("doc", {}, "at least one"),
        ("doc", {"a": "json"}, "kind must be"),
        ("doc; DROP TABLE doc", {"a": "array"}, "plain"),
        ("doc", {'a"': "array"}, "plain"),
    ],
)
def test_bad_arguments_are_refused(table, copies, message):
    with pytest.raises(ValueError, match=message):
        unpacked_query(table, "1", copies=copies)
