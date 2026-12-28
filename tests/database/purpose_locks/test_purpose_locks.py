import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import LockBusy, lock_number, named_lock  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.purpose_locks import baseline, optimized  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def db():
    with scratch() as place:
        yield place
        assert place.none_left()


@pytest.fixture
def two(db):
    with db.connect() as one, db.connect() as other:
        yield one, other


def is_free(connection, purpose, *keys):
    try:
        with named_lock(connection, purpose, *keys, wait_seconds=0.03):
            return True
    except LockBusy:
        return False


def test_equal_purposes_exclude_each_other_and_different_ones_do_not(db, two):
    one, other = two
    mail = f"{db.name} mail"  # the locks are shared by the whole database
    with named_lock(one, mail, 7):
        assert not is_free(other, mail, 7)
        assert is_free(other, mail, 8)
        assert is_free(other, mail, "7")
        assert is_free(other, f"{db.name} number", 7)
        assert is_free(one, mail, 7)  # the session itself is never refused
    assert is_free(other, mail, 7)


def test_new_children_do_not_wait_for_a_purpose_but_for_the_row(db, two):
    one, other = two
    one.execute("CREATE TABLE parent (id integer PRIMARY KEY); INSERT INTO parent VALUES (1)")
    one.execute("CREATE TABLE child (parent integer REFERENCES parent)")
    other.execute("SET lock_timeout = '50ms'")
    with named_lock(one, f"{db.name} mail", 1):
        other.execute("INSERT INTO child VALUES (1)")
    with (
        baseline.parent_lock(one, "parent", 1),
        pytest.raises(psycopg.errors.LockNotAvailable),
    ):
        other.execute("INSERT INTO child VALUES (1)")


@pytest.mark.parametrize("end", ["commit", "error", "cut"])
def test_every_end_of_the_transaction_releases_it(db, two, end):
    other, name = two[1], f"{db.name} work"
    holder = db.connect()
    if end == "cut":
        with pytest.raises(psycopg.OperationalError), named_lock(holder, name, 1):
            other.execute("SELECT pg_terminate_backend(%s, 5000)", (holder.info.backend_pid,))
            holder.execute("SELECT 1")
    elif end == "error":
        with pytest.raises(ZeroDivisionError), named_lock(holder, name, 1):
            1 / 0  # noqa: B018
    else:
        with named_lock(holder, name, 1):
            pass
    assert is_free(other, name, 1)
    holder.close()


def test_a_waiter_gets_it_when_the_holder_ends(db, two):
    one, other = two
    name, entered = f"{db.name} work", threading.Event()

    def wait_for_it():
        with named_lock(other, name, 1, wait_seconds=10):
            entered.set()

    with ThreadPoolExecutor(1) as pool:
        with named_lock(one, name, 1):
            waiting = pool.submit(wait_for_it)
            query = "SELECT wait_event_type FROM pg_stat_activity WHERE pid = %s"
            while one.execute(query, (other.info.backend_pid,)).fetchone() != ("Lock",):
                assert not entered.is_set() and not waiting.done()
        waiting.result(10)
    assert entered.is_set()


def test_opposite_orders_of_several_keys_never_deadlock(db, two):
    name, keys = f"{db.name} pair", ["a", "b", 3, "a"]
    start = threading.Barrier(2)

    def work(number):
        for _ in range(40):
            start.wait(10)
            with named_lock(two[number], name, *(keys if number else reversed(keys))):
                pass
        return True

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(work, range(2))) == [True, True]
    with named_lock(two[0], name, *keys):
        assert not any(is_free(two[1], name, key) for key in keys)


def test_inside_a_transaction_the_lock_lasts_until_its_end(db, two):
    one, other = two
    name = f"{db.name} work"
    with one.transaction():
        with named_lock(one, name, 1):
            pass
        assert not is_free(other, name, 1)
        with pytest.raises(KeyError), named_lock(one, name, 2):
            raise KeyError
        assert is_free(other, name, 2)  # taken back with its savepoint
        with other.transaction():
            other.execute("CREATE TABLE mine (x integer)")
            assert not is_free(other, name, 1)
            other.execute("INSERT INTO mine VALUES (1)")  # still usable
    assert other.execute("SELECT x FROM mine").fetchall() == [(1,)]
    assert is_free(other, name, 1)


@pytest.mark.parametrize("nested", [False, True])
def test_the_limit_of_the_session_is_back_inside_the_block(db, two, nested):
    one = two[0]
    one.execute("SET lock_timeout = '1234ms'")

    def limit():
        return one.execute("SHOW lock_timeout").fetchone()[0]

    def check():
        with named_lock(one, f"{db.name} x", 1, wait_seconds=5):
            assert limit() == "1234ms"

    if nested:
        with one.transaction():
            check()
            assert limit() == "1234ms"
    else:
        check()
    assert limit() == "1234ms"


def test_a_connection_that_does_not_commit_by_itself(db, two):
    with db.connect(autocommit=False) as connection:
        with named_lock(connection, f"{db.name} x", 1, wait_seconds=None):
            assert not is_free(two[1], f"{db.name} x", 1)
        assert is_free(two[1], f"{db.name} x", 1)


def test_two_names_with_the_same_number_only_wait(two, monkeypatch, db):
    number = lock_number(db.name, "collision")
    monkeypatch.setattr(optimized, "lock_number", lambda purpose, key: number)
    with named_lock(two[0], "a", 1):
        assert not is_free(two[1], "b", 2)
    assert is_free(two[1], "b", 2)
    with named_lock(two[0], "a", 1, 2, 3):  # one lock, not a wait for itself
        pass


def test_the_numbers_are_stable_and_unambiguous():
    assert lock_number("mail", 7) == -4304659341327733384
    pairs = [("a", "bc"), ("ab", "c"), ("a", 1), ("a", "1"), ("", ""), ('a", "b', "c"), ("ğ", "x")]
    numbers = {lock_number(*pair) for pair in pairs}
    assert len(numbers) == len(pairs)
    assert all(-(2**63) <= number < 2**63 for number in numbers)
    assert any(number < 0 for number in (lock_number("sign", n) for n in range(20)))


def test_bad_arguments(two):
    with pytest.raises(ValueError, match="at least one key"), named_lock(two[0], "x"):
        pass
    for seconds in (0, -1, 3_000_000):
        with pytest.raises(ValueError, match="wait_seconds"):
            named_lock(two[0], "x", 1, wait_seconds=seconds).__enter__()
    for key in (1.5, None, True, b"x"):
        with pytest.raises(TypeError, match="str or an int"):
            lock_number("x", key)
