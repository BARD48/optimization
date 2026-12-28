import random
import sqlite3
import threading
from contextlib import closing

import pytest

from velopt.database.delta_counter import DeltaCounter
from velopt.database.delta_counter.baseline import HotRowCounter, RecountCounter

KEYS = ["a", "b", 1, "1", b"1", 2.5]


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as opened:
        yield opened


def counter_on(connection):
    counter = DeltaCounter(connection, "likes")
    counter.create()
    return counter


@pytest.mark.parametrize("seed", range(4))
def test_it_equals_a_recount_after_any_interleaving(connection, seed):
    pick = random.Random(seed)
    counters = [kind(connection) for kind in (DeltaCounter, RecountCounter, HotRowCounter)]
    for counter in counters:
        counter.create()
    for _ in range(150):
        step = pick.random()
        if step < 0.7:
            key, amount = pick.choice(KEYS), pick.choice([1, 1, -1, 0, 10**12])
            for counter in counters:
                counter.add(key, amount)
        elif step < 0.8:
            counters[0].fold()
        elif step < 0.9 and not connection.in_transaction:
            connection.execute("BEGIN")
        elif connection.in_transaction:
            connection.execute(pick.choice(["COMMIT", "ROLLBACK"]))
        key = pick.choice(KEYS)
        assert len({counter.value(key) for counter in counters}) == 1
    values = [[counter.value(key) for key in KEYS] for counter in counters]
    assert values[0] == values[1] == values[2]


def test_a_fold_moves_everything_once(connection):
    counter = counter_on(connection)
    assert counter.fold() == 0 and counter.value("nobody") == 0
    for amount in (5, -2, -3, 7):
        counter.add("a", amount)
    assert counter.fold() == 4 and counter.fold() == 0
    assert connection.execute("SELECT * FROM likes_totals").fetchall() == [("a", 7)]
    assert connection.execute("SELECT count(*) FROM likes_deltas").fetchone() == (0,)
    counter.add("a")
    assert counter.value("a") == 8


def test_a_fold_can_be_interrupted_anywhere(connection):
    counter = counter_on(connection)
    for number in range(6):
        counter.add("ab"[number % 2], number)
    counter.fold()
    for number in range(6):
        counter.add("ab"[number % 2], number)
    interrupted = 0
    for stop_at in range(1, 2000):
        steps = 0

        def tick(stop_at=stop_at):
            nonlocal steps
            steps += 1
            return steps == stop_at

        connection.set_progress_handler(tick, 1)
        try:
            counter.fold()
        except sqlite3.OperationalError as error:
            assert "interrupted" in str(error)
            interrupted += 1
        else:
            break
        finally:
            connection.set_progress_handler(None, 0)
        assert not connection.in_transaction
        assert (counter.value("a"), counter.value("b")) == (12, 18)
    assert interrupted > 20
    assert (counter.value("a"), counter.value("b")) == (12, 18)
    assert connection.execute("SELECT count(*) FROM likes_deltas").fetchone() == (0,)


def test_a_change_belongs_to_the_transaction_of_its_data(connection):
    counter = counter_on(connection)
    connection.execute("BEGIN")
    counter.add("a")
    assert counter.fold() == 1 and connection.in_transaction
    connection.execute("ROLLBACK")
    assert counter.value("a") == 0


def test_writers_and_folds_at_the_same_time(tmp_path):
    path = tmp_path / "likes.db"
    writers, each, failures = 3, 60, []
    with closing(sqlite3.connect(path, isolation_level=None)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        reader = counter_on(connection)
        ready, done = threading.Barrier(writers + 1), threading.Event()

        def work(job):
            try:
                with closing(sqlite3.connect(path, timeout=30, isolation_level=None)) as own:
                    own.execute("PRAGMA synchronous = OFF")
                    ready.wait(10)
                    job(DeltaCounter(own, "likes"))
            except BaseException as error:
                failures.append(error)

        def write(counter):
            for number in range(each):
                counter.add(number % 2)

        def fold(counter):
            while not done.is_set():
                counter.fold()

        folder = threading.Thread(target=work, args=(fold,))
        threads = [threading.Thread(target=work, args=(write,)) for _ in range(writers)]
        for thread in (folder, *threads):
            thread.start()
        seen = []
        while any(thread.is_alive() for thread in threads):
            seen.append(reader.value(0))
        done.set()
        for thread in (folder, *threads):
            thread.join(30)
            assert not thread.is_alive()
        assert failures == []
        assert seen == sorted(seen)
        assert reader.value(0) + reader.value(1) == writers * each


def test_wrong_arguments(connection):
    counter = counter_on(connection)
    for key, amount in ((None, 1), ("a", None), ("a", "x"), ("a", 0.5)):
        with pytest.raises(sqlite3.IntegrityError):
            counter.add(key, amount)
    with pytest.raises(ValueError, match="plain"):
        DeltaCounter(connection, "likes; --")
    counter.create()
    assert counter.value("a") == 0
