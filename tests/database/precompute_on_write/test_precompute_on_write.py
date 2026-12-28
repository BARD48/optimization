import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.precompute_on_write import VersionLinks
from velopt.database.precompute_on_write.baseline import VersionQuery

NAMES = {"key": "id", "series": "title", "version": "year"}
COLUMNS = ("id", "title", "year")


@pytest.fixture(params=["", None], ids=["implicit", "autocommit"])
def connection(request):
    with closing(sqlite3.connect(":memory:", isolation_level=request.param)) as opened:
        opened.execute("CREATE TABLE rules (id INTEGER PRIMARY KEY, title, year, note)")
        yield opened


def on(connection):
    links = VersionLinks(connection, "rules", **NAMES)
    links.install()
    return links, VersionQuery(connection, "rules", **NAMES)


def compare(links, query, connection):
    assert links.current(COLUMNS) == query.current(COLUMNS)
    keys = [key for (key,) in connection.execute("SELECT id FROM rules")]
    assert [links.newer(key) for key in keys] == [query.newer(key) for key in keys]
    stored = connection.execute("SELECT key FROM rules_links ORDER BY key").fetchall()
    assert stored == sorted((key,) for key in keys)


@pytest.mark.parametrize("seed", range(4))
def test_the_links_equal_the_query_after_any_change(connection, seed):
    pick = random.Random(seed)
    connection.execute("INSERT INTO rules (title, year) VALUES ('a', 5), ('a', 1), (NULL, 3)")
    connection.commit()
    links, query = on(connection)
    compare(links, query, connection)
    writes = (
        "INSERT OR IGNORE INTO rules (id, title, year) VALUES (:key, :title, :year)",
        "INSERT INTO rules (title, year) VALUES (:title, :year), (:title, :other)",
        "INSERT INTO rules (id, title, year) VALUES (:key, :title, :year) "
        "ON CONFLICT (id) DO UPDATE SET year = excluded.year",
        "UPDATE rules SET year = :year WHERE id = :key",
        "UPDATE rules SET title = :title, year = :year WHERE id % 3 = :key % 3",
        "UPDATE rules SET year = 10 - year WHERE title = :title",
        "UPDATE OR IGNORE rules SET id = id + 7 WHERE id = :key",
        "UPDATE rules SET note = 'x' WHERE id = :key",
        "DELETE FROM rules WHERE id = :key",
        "DELETE FROM rules WHERE title = :title AND year < :year",
    )
    for _ in range(100):
        values = {
            "key": pick.randrange(1, 25),
            "title": pick.choice(["a", "b", "c", None]),
            "year": pick.choice([None, *range(6)]),
            "other": pick.randrange(6),
        }
        connection.execute("SAVEPOINT attempt")
        connection.execute(pick.choice(writes), values)
        if pick.random() < 0.2:
            connection.execute("ROLLBACK TO attempt")
        connection.execute("RELEASE attempt")
        compare(links, query, connection)


@pytest.mark.parametrize("years", [(1, 2, 3), (3, 2, 1), (2, 3, 1), (2, 1, 3)])
def test_the_order_of_arrival_does_not_matter(connection, years):
    links, _ = on(connection)
    connection.executemany(
        "INSERT INTO rules (id, title, year) VALUES (?, 'a', ?)", ((y * 10, y) for y in years)
    )
    assert [links.newer(key) for key in (10, 20, 30, 99)] == [20, 30, None, None]
    assert links.current(["id"]) == [(30,)]


def test_a_write_touches_only_its_neighbours(connection):
    links, _ = on(connection)
    connection.executemany(
        "INSERT INTO rules (title, year) VALUES ('a', ?)", ((n * 2,) for n in range(100))
    )
    before = connection.total_changes
    connection.execute("INSERT INTO rules (title, year) VALUES ('a', 51)")
    assert connection.total_changes - before == 3
    connection.execute("UPDATE rules SET note = 'x'")
    assert connection.total_changes - before == 104
    assert links.newer(26) == 101 and links.newer(101) == 27


def test_the_work_of_a_write_does_not_grow_with_the_table(connection):
    on(connection)
    work = []
    for start in (0, 100, 2000):
        connection.executemany(
            "INSERT INTO rules (title, year) VALUES (?, ?)",
            ((f"rule {n // 10}", n) for n in range(start, start * 2)),
        )
        steps = []
        connection.set_progress_handler(lambda steps=steps: steps.append(1), 1)
        connection.execute("INSERT INTO rules (id, title, year) VALUES (0, 'rule 11', 114)")
        connection.execute("UPDATE rules SET year = 116 WHERE id = 0")
        connection.execute("DELETE FROM rules WHERE id = 0")
        connection.set_progress_handler(None, 0)
        work.append(len(steps))
    assert work[2] < work[1] * 2


def test_rebuild_after_writes_without_triggers(connection):
    connection.execute("INSERT INTO rules (title, year) VALUES ('a', 1)")
    links, query = on(connection)
    connection.execute("DROP TRIGGER rules_links_insert")
    connection.execute("INSERT INTO rules (title, year) VALUES ('a', 2), ('b', 1), (NULL, NULL)")
    assert links.current(["id"]) == [(1,)]
    links.rebuild()
    compare(links, query, connection)
    connection.commit()
    links.install()
    links.install()
    compare(links, query, connection)
    assert not connection.in_transaction


def test_install_joins_the_callers_transaction(connection):
    connection.execute("BEGIN")
    on(connection)
    assert connection.in_transaction
    connection.rollback()
    names = connection.execute("SELECT name FROM sqlite_master").fetchall()
    assert names == [("rules",)]


def test_wrong_names(connection):
    with pytest.raises(ValueError, match="plain"):
        VersionLinks(connection, "rules", **{**NAMES, "series": "title, year"})
    with pytest.raises(sqlite3.OperationalError):
        VersionLinks(connection, "missing", **NAMES).install()
    assert not connection.in_transaction
