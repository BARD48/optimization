import random
import threading
from collections import Counter

import pytest

from velopt.reliability.write_behind import WriteBehind, WriteBehindFull
from velopt.reliability.write_behind.baseline import WriteThrough


class Store:
    def __init__(self, fails=lambda: False):
        self.table, self.writes, self.fails = Counter(), 0, fails
        self.active = 0
        self.written = threading.Semaphore(0)
        self.failed = threading.Semaphore(0)

    def __call__(self, sums):
        self.active += 1
        assert self.active == 1, "two writes at once"
        try:
            if self.fails():
                self.failed.release()
                raise ConnectionError("down")
            self.table.update(sums)
            self.writes += 1
            self.written.release()
        finally:
            self.active -= 1


@pytest.fixture(autouse=True)
def no_thread_is_left():
    before = set(threading.enumerate())
    yield
    assert set(threading.enumerate()) <= before


def test_totals_are_exact_with_many_threads_and_a_store_that_fails_now_and_then():
    pick = random.Random(1)
    store = Store(lambda: pick.random() < 0.4)
    behind = WriteBehind(store, interval=0.001, max_events=50)
    sent, barrier = [Counter() for _ in range(6)], threading.Barrier(6)

    def work(mine, seed):
        choose = random.Random(seed)
        barrier.wait(10)
        for _ in range(3000):
            key, amount = choose.randrange(40), choose.randint(-3, 9)
            mine[key] += amount
            behind.add(key, amount)

    threads = [threading.Thread(target=work, args=(sent[n], n)) for n in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    store.fails = lambda: False
    behind.close()
    expected = {key: sum(mine[key] for mine in sent) for key in range(40)}
    assert {key: store.table[key] for key in range(40)} == expected
    assert behind.waiting == {} and store.writes < 6 * 3000


def test_the_number_of_events_triggers_a_write():
    store = Store()
    with WriteBehind(store, interval=3600, max_events=10) as behind:
        for _ in range(9):
            behind.add("a")
        assert store.writes == 0 and behind.waiting == {"a": 9}
        behind.add("a")
        assert store.written.acquire(timeout=10)
        assert store.table == {"a": 10}


def test_the_interval_triggers_a_write_and_empty_ones_are_left_out():
    store = Store()
    with WriteBehind(store, interval=0.005) as behind:
        behind.add("a", 5)
        assert store.written.acquire(timeout=10)
        behind.flush()
        behind.flush()
    assert store.table == {"a": 5} and store.writes == 1


def test_closing_writes_the_rest_and_ends_the_thread():
    store = Store()
    behind = WriteBehind(store, interval=3600)
    behind.add("a")
    behind.add("b", 2.5)
    behind.close()
    behind.close()
    assert store.table == {"a": 1, "b": 2.5} and store.writes == 1
    with pytest.raises(RuntimeError, match="closed"):
        behind.add("a")


def test_sums_come_back_after_an_error_with_what_came_meanwhile():
    during = []

    def write(sums):
        with pytest.raises(TypeError):
            sums["a"] = 0
        during.append(dict(sums))
        if len(during) == 1:
            behind.add("a", 10)  # ``add`` does not wait for the write
            behind.add("c")
            raise ConnectionError

    behind = WriteBehind(write, interval=3600)
    behind.add("a")
    behind.add("b")
    with pytest.raises(ConnectionError):
        behind.flush()
    assert isinstance(behind.last_error, ConnectionError)
    assert behind.waiting == {"a": 11, "b": 1, "c": 1}
    behind.close()
    assert behind.last_error is None and during[1] == {"a": 11, "b": 1, "c": 1}


def test_a_store_that_is_down_is_asked_once_per_interval_not_once_per_event():
    store = Store(lambda: True)
    behind = WriteBehind(store, interval=3600, max_events=5)
    for _ in range(5):
        behind.add("a")
    assert store.failed.acquire(timeout=10)
    # Wait until the error is noted: from then on no event wakes the thread.
    for _ in range(10_000):
        if behind.last_error:
            break
        threading.Event().wait(0.001)
    for _ in range(500):
        behind.add("a")
    assert not store.failed.acquire(timeout=0.05)
    store.fails = lambda: False
    behind.close()
    assert store.table == {"a": 505}


def test_the_number_of_waiting_keys_is_bounded():
    store = Store(lambda: True)
    behind = WriteBehind(store, interval=3600, max_keys=3)
    for key in "abc":
        behind.add(key)
    with pytest.raises(WriteBehindFull):
        behind.add("d")
    behind.add("a")  # a key that is there already has room
    assert behind.waiting == {"a": 2, "b": 1, "c": 1}
    store.fails = lambda: False
    behind.flush()
    behind.add("d")
    behind.close()
    assert store.table == {"a": 2, "b": 1, "c": 1, "d": 1}


def test_closing_while_the_store_is_down_raises_and_keeps_the_sums():
    store = Store(lambda: True)
    behind = WriteBehind(store, interval=3600)
    behind.add("a", 3)
    with pytest.raises(ConnectionError):
        behind.close()
    assert behind.waiting == {"a": 3}
    store.fails = lambda: False
    behind.close()
    assert store.table == {"a": 3} and behind.waiting == {}


def test_closing_does_not_wait_for_ever():
    entered, go_on = threading.Event(), threading.Event()

    def write(sums):
        entered.set()
        go_on.wait(10)

    behind = WriteBehind(write, interval=3600, max_events=1)
    behind.add("a")
    assert entered.wait(10)
    with pytest.raises(TimeoutError):
        behind.close(timeout=0.01)
    go_on.set()
    behind.close()


def test_the_usual_way_writes_each_event():
    store = Store()
    through = WriteThrough(store)
    for key in "aab":
        through.add(key)
    assert store.table == {"a": 2, "b": 1} and store.writes == 3


@pytest.mark.parametrize("options", [{"interval": 0}, {"max_events": 0}, {"max_keys": 0}])
def test_impossible_settings_are_refused(options):
    with pytest.raises(ValueError):
        WriteBehind(print, **options)
