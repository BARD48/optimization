import pytest

psycopg = pytest.importorskip("psycopg")

from experiments.database.convert_without_exceptions import baseline, create_converter  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

HARD = {
    "integer": ["7", " -7 ", "2147483647", "2147483648", "1.0", "0x1F", "1_000", "1__0", "\u0663"],
    "bigint": ["9223372036854775807", "9223372036854775808", "--1", "+5"],
    "numeric": ["12.50", "12,50", "1e3", "1e999999", "NaN", "-Infinity", ".", "1 2", "0.0000"],
    "double precision": ["1e308", "1e309", "1e-400", "inf", "nan", "1.5f"],
    "boolean": ["yes", "of", "TRUE", "1", "2", "o"],
    "date": ["2024-02-29", "2023-02-29", "infinity", "0000-01-01", "4714-11-23 BC", "Jan 7 2020"],
    "timestamp with time zone": ["2020-01-01 24:00Z", "2020-01-01 25:00", "2020-01-01 Mars/Base"],
    "uuid": ["a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11", "{a0eebc999c0b4ef8bb6d6bb9bd380a11}", "a0ee"],
    "jsonb": ['{"a": [1, 2]}', '{"a": 1', '"\\u0000"', '"\\ud800"', "NaN", "null", "1e999999"],
    "integer[]": ["{1,2}", "{1,2", "{1,x}", "{{1},{2,3}}", "{}", "[0:1]={5,6}"],
}
ALWAYS = ["", " ", "x", "null", "\u00e9", "'", "9" * 400, None]


@pytest.fixture(scope="module")
def session():
    with scratch() as place, place.connect() as connection:
        yield connection


@pytest.mark.parametrize("type_name", HARD)
def test_the_same_result_for_hard_texts(session, type_name):
    baseline.create_converter(session, "caught", type_name)
    create_converter(session, "asked", type_name)
    texts = HARD[type_name] + ALWAYS
    rows = session.execute(
        "SELECT value, caught(value)::text, asked(value)::text, pg_typeof(asked(value))::text"
        " FROM unnest(%s::text[]) value",
        (texts,),
    ).fetchall()
    session.execute("DROP FUNCTION caught, asked")
    assert [row[0] for row in rows] == texts
    for text, caught, asked, result_type in rows:
        assert asked == caught, text
        assert result_type == type_name
    assert any(asked is not None for _, _, asked, _ in rows)
    assert sum(asked is None for _, _, asked, _ in rows) >= 5


def test_a_constant_is_not_converted_too_early(session):
    create_converter(session, "asked", "integer")
    assert session.execute("SELECT asked('soon'), asked('5'), asked(NULL)").fetchone() == (
        None,
        5,
        None,
    )
    assert session.execute("SELECT 1 WHERE asked('soon') IS NULL").fetchone() == (1,)
    session.execute("DROP FUNCTION asked")


def test_a_parallel_query_gives_the_same(session):
    create_converter(session, "asked", "numeric")
    session.execute(
        "CREATE TABLE import AS SELECT CASE WHEN n % 3 = 0 THEN 'x' ELSE n::text END AS value"
        " FROM generate_series(1, 3000) n"
    )
    query = "SELECT count(asked(value)), sum(asked(value)) FROM import"
    alone = session.execute(query).fetchone()
    with session.transaction():
        session.execute("SET LOCAL parallel_setup_cost = 0")
        session.execute("SET LOCAL parallel_tuple_cost = 0")
        session.execute("SET LOCAL min_parallel_table_scan_size = 0")
        plan = "\n".join(line for (line,) in session.execute(f"EXPLAIN {query}"))
        assert "Gather" in plan
        assert session.execute(query).fetchone() == alone == (2000, 3000000)
    session.execute("DROP FUNCTION asked")


def test_names_are_quoted_and_the_function_can_be_replaced(session):
    schema = session.execute("SELECT current_schema()").fetchone()[0]
    for _ in range(2):
        create_converter(session, f'{schema}.to "int"', "int4")
    call = f'SELECT {schema}."to ""int"""(%s)'
    assert session.execute(call, ("5",)).fetchone() == (5,)


@pytest.mark.parametrize("module_create", [baseline.create_converter, create_converter])
@pytest.mark.parametrize("type_name", ["no_such_type", "numeric(5,2)", "int; DROP TABLE x", ""])
def test_an_unknown_type_is_refused(session, module_create, type_name):
    with pytest.raises((ValueError, psycopg.errors.SyntaxError)):
        module_create(session, "asked", type_name)
    assert session.execute("SELECT to_regprocedure('asked(text)')").fetchone() == (None,)
