import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.rows_digest import baseline, compare_tables, range_starts, table_digest

COLUMNS = ["a", "b"]


@pytest.fixture
def copies():
    with (
        closing(sqlite3.connect(":memory:")) as left,
        closing(sqlite3.connect(":memory:")) as right,
    ):
        for connection in (left, right):
            connection.execute("CREATE TABLE t (id, a, b)")  # any type anywhere
            connection.execute("CREATE INDEX t_id ON t (id)")
        yield left, right


def fill(connection, rows):
    connection.executemany("INSERT INTO t VALUES (?, ?, ?)", rows)
    connection.commit()


def both(copies, **options):
    ours = compare_tables(*copies, "t", "id", COLUMNS, **options)
    usual = baseline.compare_by_fetching(*copies, "t", "id", COLUMNS)
    found = (ours.missing, ours.extra, ours.changed)
    assert found == (usual.missing, usual.extra, usual.changed)
    assert not any(connection.in_transaction for connection in copies)
    return (*found, ours.rows_sent)


ROWS = [(n, f"name {n}", n % 5) for n in range(1, 1001)]


def test_equal_tables_send_only_digests(copies):
    fill(copies[0], ROWS)
    fill(copies[1], random.Random(1).sample(ROWS, len(ROWS)))  # stored in another order
    assert both(copies, rows_per_range=100) == ([], [], [], 9 + 10 + 10)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("UPDATE t SET a = 'name 501' WHERE id = 500", ([], [], [500])),
        ("UPDATE t SET b = '0' WHERE id = 500", ([], [], [500])),
        ("UPDATE t SET b = 0.0 WHERE id = 500", ([], [], [500])),
        ("UPDATE t SET b = NULL WHERE id = 500", ([], [], [500])),
        ("UPDATE t SET a = CAST(a AS BLOB) WHERE id = 500", ([], [], [500])),
        ("UPDATE t SET a = 'name 500 ' WHERE id = 500", ([], [], [500])),
        ("DELETE FROM t WHERE id = 1", ([1], [], [])),
        ("DELETE FROM t WHERE id = 1000", ([1000], [], [])),
        ("INSERT INTO t VALUES (0, 'x', 1)", ([], [0], [])),
        ("INSERT INTO t VALUES (5000, 'x', 1)", ([], [5000], [])),
        ("INSERT INTO t VALUES (NULL, 'x', 1)", ([], [None], [])),
        ("INSERT INTO t VALUES (7.5, 'x', 1)", ([], [7.5], [])),
        ("INSERT INTO t VALUES ('7', 'x', 1)", ([], ["7"], [])),
        ("UPDATE t SET id = 2000 WHERE id = 500", ([500], [2000], [])),
        ("INSERT INTO t SELECT * FROM t WHERE id = 500", ([], [], [500])),
        ("INSERT INTO t SELECT t.* FROM t, (VALUES (1), (2)) WHERE id = 500", ([], [], [500])),
        ("DELETE FROM t", ([row[0] for row in ROWS], [], [])),
    ],
)
def test_every_single_difference_is_found(copies, change, expected):
    for connection in copies:
        fill(connection, ROWS)
    copies[1].execute(change)
    copies[1].commit()
    *found, sent = both(copies, rows_per_range=50)
    assert tuple(found) == expected
    if len(found[0]) < 1000:
        assert sent < 400  # two ranges at the most, on both sides


def test_values_do_not_flow_into_each_other(copies):
    fill(copies[0], [(1, "ab", "c"), (2, "", None), (3, "1", 1)])
    fill(copies[1], [(1, "a", "bc"), (2, None, ""), (3, 1, "1")])
    assert both(copies)[:3] == ([], [], [1, 2, 3])


def test_swapped_rows_of_one_range_do_not_cancel_out(copies):
    fill(copies[0], [(1, "x", 1), (2, "y", 2)])
    fill(copies[1], [(1, "y", 2), (2, "x", 1)])
    assert both(copies)[:3] == ([], [], [1, 2])


@pytest.mark.parametrize("seed", range(4))
def test_random_tables_against_the_baseline(copies, seed):
    pick = random.Random(seed)
    values = [None, 0, 1, 1.0, "1", "", b"", b"1", "ğ", -(2**63), 1e-300, float("inf")]
    keys = [None, 1, 2, 2.5, "2", "a", b"a", *range(3, 40)]
    rows = [(pick.choice(keys), pick.choice(values), pick.choice(values)) for _ in range(120)]
    fill(copies[0], rows)
    other = [row for row in rows if pick.random() > 0.05]
    other += [(pick.choice(keys), pick.choice(values), 1) for _ in range(5)]
    pick.shuffle(other)
    fill(copies[1], other)
    for size in (1, 25, 1000):
        both(copies, rows_per_range=size)


def test_empty_tables_and_one_row(copies):
    assert both(copies) == ([], [], [], 2)
    fill(copies[1], [(1, "x", 1)])
    assert both(copies)[:3] == ([], [1], [])
    fill(copies[0], [(1, "x", 1)])
    assert both(copies)[:3] == ([], [], [])


def test_ranges_cover_every_row_once(copies):
    left = copies[0]
    fill(left, [*ROWS, (None, "no key", 0), (500, "again", 1)])
    starts = range_starts(left, "t", "id", 100)
    digests = table_digest(left, "t", "id", COLUMNS, starts)
    assert [one.start for one in digests] == [None, *starts]
    assert sum(one.rows for one in digests) == 1002
    (whole,) = table_digest(left, "t", "id", COLUMNS)
    total = sum(int(one.digest, 16) for one in digests) % 2**128
    assert whole.digest == f"{total:032x}" and whole.rows == 1002
    assert table_digest(left, "t", "id", ["b", "a"])[0].digest != whole.digest


def test_each_side_is_read_in_one_state(tmp_path):
    path = tmp_path / "t.db"
    with (
        closing(sqlite3.connect(path)) as left,
        closing(sqlite3.connect(path)) as writer,
        closing(sqlite3.connect(":memory:")) as right,
    ):
        left.execute("PRAGMA journal_mode = WAL")
        left.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, a, b)")
        fill(left, ROWS)
        left.backup(right)
        reads = []

        def interfere(statement):
            reads.append(statement)
            if "velopt_rows_digest" in statement:
                with writer:
                    writer.execute("DELETE FROM t WHERE id = ?", (1001 - len(reads),))

        left.set_trace_callback(interfere)
        found = compare_tables(left, right, "t", "id", COLUMNS, rows_per_range=100)
        left.set_trace_callback(None)
        assert (found.missing, found.extra, found.changed) == ([], [], [])
        assert compare_tables(left, right, "t", "id", COLUMNS).extra != []


def test_an_open_transaction_is_left_open(copies):
    copies[0].execute("INSERT INTO t VALUES (1, 'mine', 1)")
    assert compare_tables(*copies, "t", "id", COLUMNS).missing == [1]
    assert copies[0].in_transaction and not copies[1].in_transaction


def test_bad_arguments(copies):
    for arguments in (("t; --", "id", COLUMNS), ("t", "i d", COLUMNS), ("t", "id", ["a)"])):
        with pytest.raises(ValueError, match="plain"):
            compare_tables(*copies, *arguments)
    with pytest.raises(ValueError, match="at least one column"):
        table_digest(copies[0], "t", "id", [])
    with pytest.raises(ValueError, match="rows_per_range"):
        compare_tables(*copies, "t", "id", COLUMNS, rows_per_range=0)
    with pytest.raises(sqlite3.OperationalError, match="missing"):
        compare_tables(*copies, "t", "id", ["missing"])
    assert not copies[0].in_transaction
