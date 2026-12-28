import sqlite3
from contextlib import closing

import pytest

from velopt.database.single_snapshot_reads import read_together
from velopt.database.single_snapshot_reads.baseline import read_apart

QUERIES = {
    "balance": "SELECT balance FROM account",
    "sum": "SELECT sum(amount) FROM bookings",
    "big": ("SELECT amount FROM bookings WHERE amount > ? ORDER BY amount", (5,)),
    "small": ("SELECT count(*) FROM bookings WHERE amount < :limit", {"limit": 5}),
}


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "bank.db"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("CREATE TABLE account (balance INTEGER)")
        connection.execute("CREATE TABLE bookings (amount INTEGER)")
        connection.execute("INSERT INTO account VALUES (16)")
        connection.executemany("INSERT INTO bookings VALUES (?)", [(3,), (6,), (7,), (None,)])
        connection.commit()
    return path


@pytest.fixture(params=["", None], ids=["implicit", "autocommit"])
def reader(path, request):
    with closing(sqlite3.connect(path, timeout=0, isolation_level=request.param)) as opened:
        yield opened


@pytest.fixture
def busy(path):
    """Makes a connection on which each SELECT is preceded by a booking of somebody else."""
    booked = []
    with closing(sqlite3.connect(path, timeout=0)) as writer:

        def book(statement):
            if statement.startswith("SELECT"):
                with writer:
                    writer.execute("INSERT INTO bookings VALUES (1)")
                    writer.execute("UPDATE account SET balance = balance + 1")
                booked.append(statement)

        def watch(connection):
            connection.set_trace_callback(book)
            return connection

        yield watch, booked


def test_the_same_as_separate_reads_when_nobody_writes(path, reader):
    expected = {"balance": [(16,)], "sum": [(16,)], "big": [(6,), (7,)], "small": [(1,)]}
    assert read_together(reader, QUERIES) == expected
    assert read_apart(lambda: sqlite3.connect(path), QUERIES) == expected
    assert list(read_together(reader, QUERIES)) == list(QUERIES)
    assert not reader.in_transaction


def test_separate_reads_disagree_beside_a_writer(path, busy):
    watch, booked = busy
    apart = read_apart(lambda: watch(sqlite3.connect(path)), QUERIES)
    assert len(booked) == len(QUERIES)
    assert apart["balance"] != apart["sum"]


def test_reads_together_agree_beside_a_writer(reader, busy):
    watch, booked = busy
    watch(reader)
    first = read_together(reader, QUERIES)
    assert len(booked) == len(QUERIES)
    assert first["balance"] == first["sum"] == [(17,)]
    second = read_together(reader, QUERIES)
    assert second["balance"] == second["sum"] == [(21,)]


def test_an_open_transaction_is_joined_and_stays_open(reader):
    reader.execute("BEGIN")
    reader.execute("INSERT INTO bookings VALUES (100)")
    assert read_together(reader, QUERIES)["big"] == [(6,), (7,), (100,)]
    assert reader.in_transaction
    with pytest.raises(sqlite3.OperationalError):
        read_together(reader, {"bad": "SELECT nothing FROM nowhere"})
    assert reader.in_transaction
    reader.rollback()
    assert read_together(reader, QUERIES)["big"] == [(6,), (7,)]


def test_no_write_lock_is_taken(path, reader):
    with closing(sqlite3.connect(path, timeout=0)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        assert read_together(reader, QUERIES)["balance"] == [(16,)]


@pytest.mark.parametrize(
    ("bad", "error"),
    [
        ("SELECT nothing FROM nowhere", sqlite3.OperationalError),
        ("INSERT INTO bookings VALUES (1)", ValueError),
        ("SELECT amount FROM bookings WHERE amount = ?", sqlite3.ProgrammingError),
    ],
)
def test_an_error_leaves_no_transaction(reader, bad, error):
    with pytest.raises(error):
        read_together(reader, {"good": "SELECT 1", "bad": bad})
    assert not reader.in_transaction
    assert reader.execute("SELECT count(*) FROM bookings").fetchone() == (4,)


def test_an_interruption_leaves_no_transaction(reader):
    reader.set_progress_handler(lambda: 1, 1)
    with pytest.raises(sqlite3.OperationalError, match="interrupted"):
        read_together(reader, QUERIES)
    reader.set_progress_handler(None, 1)
    assert not reader.in_transaction
    assert read_together(reader, QUERIES)["balance"] == [(16,)]


def test_no_queries_and_row_factory(reader):
    assert read_together(reader, {}) == {}
    reader.row_factory = sqlite3.Row
    assert read_together(reader, QUERIES)["balance"][0]["balance"] == 16
