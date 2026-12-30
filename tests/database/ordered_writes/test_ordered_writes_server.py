"""With a real server: the crosswise deadlock, and the same steps in one order."""

import contextlib
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.ordered_writes import (  # noqa: E402
    baseline,
    in_lock_order,
    keep_last,
    lock_in_order,
    upsert_in_order,
)

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def db():
    with scratch(statement_seconds=10) as place:
        with place.connect() as connection:
            connection.execute("CREATE TABLE stock (name text PRIMARY KEY, amount integer)")
        yield place
        assert place.none_left()


@pytest.fixture
def two(db):
    with db.connect() as one, db.connect() as other:
        for connection in (one, other):
            connection.execute("SET lock_timeout = '8s'")
            # Without the right to set it, the default of one second is inside every limit here.
            with contextlib.suppress(psycopg.errors.InsufficientPrivilege):
                connection.execute("SET deadlock_timeout = '100ms'")
        yield one, other


def wait_until_waiting(db, connection, work):
    """Until the server shows that this session waits for a lock."""
    query = "SELECT wait_event_type FROM pg_stat_activity WHERE pid = %s"
    deadline = time.monotonic() + 8
    while db.admin.execute(query, (connection.info.backend_pid,)).fetchone() != ("Lock",):
        assert not work.done(), work.result()
        assert time.monotonic() < deadline
        time.sleep(0.01)


def write(connection, *rows):
    baseline.upsert_as_given(connection, "stock", ["name"], ["amount"], rows, merge=keep_last)


def victim(connection, row):
    """Write one row; 1 if the server ended the transaction, which is then given up."""
    try:
        write(connection, row)
    except psycopg.errors.DeadlockDetected:
        # The write ran in a savepoint: only the end of the transaction frees the earlier lock.
        connection.execute("ROLLBACK")
        return 1
    return 0


def test_crosswise_orders_deadlock(db, two):
    one, other = two
    one.execute("BEGIN")
    other.execute("BEGIN")
    write(one, ("a", 1))
    write(other, ("b", 2))
    with ThreadPoolExecutor(1) as pool:
        waiting = pool.submit(victim, one, ("b", 1))
        wait_until_waiting(db, one, waiting)
        assert victim(other, ("a", 2)) + waiting.result(15) == 1
    one.execute("ROLLBACK")
    other.execute("ROLLBACK")


def test_the_same_steps_in_one_order_only_wait(db, two):
    one, other = two
    first, second = in_lock_order([("b", 1), ("a", 1)]), in_lock_order([("a", 2), ("b", 2)])
    one.execute("BEGIN")
    other.execute("BEGIN")
    write(one, first[0])
    with ThreadPoolExecutor(1) as pool:
        waiting = pool.submit(write, other, second[0])
        wait_until_waiting(db, other, waiting)
        write(one, first[1])  # the earlier writer never waits for the later one
        one.execute("COMMIT")
        waiting.result(15)
    write(other, second[1])
    other.execute("COMMIT")
    assert one.execute("SELECT * FROM stock ORDER BY name").fetchall() == [("a", 2), ("b", 2)]


@pytest.mark.parametrize("existing", [False, True])
def test_a_second_ordered_batch_queues_behind_the_first(db, two, existing):
    one, other = two
    rows = [(f"k{number:03}", 1) for number in range(50)]
    if existing:
        assert upsert_in_order(one, "stock", ["name"], ["amount"], rows) == 50
    later = [(name, 2) for name, _ in reversed(rows)]
    one.execute("BEGIN")
    assert upsert_in_order(one, "stock", ["name"], ["amount"], rows) == 50
    with ThreadPoolExecutor(1) as pool:
        waiting = pool.submit(upsert_in_order, other, "stock", ["name"], ["amount"], later)
        wait_until_waiting(db, other, waiting)
        one.execute("COMMIT")
        assert waiting.result(15) == 50
    assert one.execute("SELECT count(*), sum(amount) FROM stock").fetchone() == (50, 100)


def test_two_writers_over_reversed_batches_never_deadlock(db, two):
    start = threading.Barrier(2)

    def work(number):
        draw = random.Random(number)
        for _ in range(20):
            names = draw.sample([f"k{n}" for n in range(60)], 40)
            start.wait(10)
            upsert_in_order(
                two[number], "stock", ["name"], ["amount"], [(name, number) for name in names]
            )
        return True

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(work, range(2))) == [True, True]


def test_the_database_locks_in_the_order_of_python(db, two):
    one = two[0]
    names = ["a", "B", "b", "_", "10", "9", "é", "z", "Z", "ß", "\U0001f600"]
    upsert_in_order(one, "stock", ["name"], ["amount"], [(name, 0) for name in names])
    keys = [(name,) for name in [*names, "absent"]]
    with one.transaction():
        assert lock_in_order(one, "stock", ["name"], keys) == in_lock_order(
            (name,) for name in names
        )
        other = two[1]
        other.execute("SET lock_timeout = '100ms'")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            other.execute("UPDATE stock SET amount = 1 WHERE name = 'a'")


def test_pairs_of_numbers_and_text_can_be_locked(db, two):
    one = two[0]
    one.execute("CREATE TABLE pair (n integer, name varchar(8), PRIMARY KEY (n, name))")
    upsert_in_order(one, "pair", ["n", "name"], [], [(2, "b"), (1, "b"), (1, "A")])
    with one.transaction():
        found = lock_in_order(one, "pair", ["n", "name"], [(2, "b"), (1, "b"), (1, "A")])
    assert found == [(1, "A"), (1, "b"), (2, "b")]


def test_one_statement_refuses_a_key_twice(db, two):
    with pytest.raises(psycopg.errors.CardinalityViolation):
        two[0].execute(
            "INSERT INTO stock VALUES ('a', 1), ('a', 2)"
            " ON CONFLICT (name) DO UPDATE SET amount = EXCLUDED.amount"
        )
