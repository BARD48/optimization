import sqlite3
from contextlib import closing

import pytest

from velopt.database.limit_plus_one import baseline, fetch_capped

ALL = "SELECT id FROM entries ORDER BY id"


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, amount)")
        opened.executemany(
            "INSERT INTO entries (amount) VALUES (?)", ((n % 4 or None,) for n in range(20))
        )
        yield opened


@pytest.mark.parametrize(
    ("cap", "count", "more"),
    [(19, 19, True), (20, 20, False), (21, 20, False), (0, 0, True), (1, 1, True)],
)
def test_the_flag_is_exact_around_the_cap(connection, cap, count, more):
    rows, flag = fetch_capped(connection, ALL, cap=cap)
    assert rows == [(n + 1,) for n in range(count)] and flag is more


def test_no_rows_at_all(connection):
    for cap in (0, 1, 5):
        assert fetch_capped(connection, "SELECT 1 WHERE 0", cap=cap) == ([], False)


@pytest.mark.parametrize(
    "sql",
    [
        ALL,
        "SELECT id, amount FROM entries WHERE amount >= :low ORDER BY amount DESC, id",
        "SELECT amount, count(*) FROM entries GROUP BY amount ORDER BY amount",
        "SELECT a.id, b.id FROM entries a JOIN entries b ON a.amount = b.amount ORDER BY 1, 2",
        "SELECT id FROM entries UNION ALL SELECT amount FROM entries ORDER BY 1",
        "WITH some AS (SELECT id FROM entries LIMIT 6) SELECT id FROM some ORDER BY id",
        "SELECT id FROM entries ORDER BY id -- the newest are at the end",
    ],
)
def test_the_same_as_counting(connection, sql):
    values = {"low": 2} if ":low" in sql else None
    total = connection.execute(f"SELECT count(*) FROM ({sql}\n)", values or {}).fetchone()[0]
    for cap in {0, 1, 5, total - 1, total, total + 1}:
        capped = fetch_capped(connection, sql, values, cap=cap)
        assert capped == baseline.fetch_capped(connection, sql, values, cap=cap)
        assert capped.more is (total > cap) and len(capped.rows) == min(cap, total)


def test_the_reading_stops_one_row_after_the_cap(connection):
    read = []
    connection.create_function("seen", 1, lambda key: read.append(key) or key)
    sql = "SELECT seen(id) FROM entries ORDER BY entries.id"
    assert fetch_capped(connection, sql, cap=3).more
    assert read == [1, 2, 3, 4]


@pytest.mark.parametrize("sql", [f"{ALL} LIMIT 5", f"{ALL};"])
def test_a_query_that_cannot_be_capped_is_an_error(connection, sql):
    with pytest.raises((sqlite3.OperationalError, sqlite3.Warning, sqlite3.ProgrammingError)):
        fetch_capped(connection, sql, cap=2)


def test_a_negative_cap(connection):
    with pytest.raises(ValueError, match="cap"):
        fetch_capped(connection, ALL, cap=-1)
