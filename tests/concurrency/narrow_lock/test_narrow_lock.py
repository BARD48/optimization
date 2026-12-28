import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.concurrency.narrow_lock import KeyedStore, baseline

LIMIT = 5


class TimedLock:
    """A lock that adds up, on a fake clock, how long it was held."""

    def __init__(self, clock):
        self.clock, self.held, self._lock = clock, 0, threading.Lock()

    def __enter__(self):
        self._lock.acquire()
        self._since = self.clock[0]

    def __exit__(self, *_):
        self.held += self.clock[0] - self._since
        self._lock.release()


@pytest.mark.parametrize(("make", "held"), [(baseline.KeyedStore, 300), (KeyedStore, 0)])
def test_the_lock_is_not_held_during_the_work(make, held):
    store, clock = make(), [0]
    store._lock = TimedLock(clock)

    def compute(key):
        clock[0] += 100  # the work takes 100 units
        return key * 2

    assert [store.get(key, compute) for key in (1, 2, 1, 3, 3)] == [2, 4, 2, 6, 6]
    assert store._lock.held == held


def test_others_are_served_while_one_key_is_computed():
    store, begun, finish = KeyedStore(), threading.Event(), threading.Event()
    store.get("known", len)

    def slow(key):
        begun.set()
        assert finish.wait(LIMIT)
        return "slow"

    with ThreadPoolExecutor(2) as pool:
        waiting = pool.submit(store.get, "slow", slow)
        assert begun.wait(LIMIT)
        assert pool.submit(store.get, "known", len).result(LIMIT) == 5
        assert pool.submit(store.get, "new", len).result(LIMIT) == 3
        assert not waiting.done()
        finish.set()
        assert waiting.result(LIMIT) == "slow"


def test_callers_that_miss_together_all_get_the_one_published_value():
    store, together = KeyedStore(), threading.Barrier(6)

    def compute(key):
        together.wait(LIMIT)
        return object()

    with ThreadPoolExecutor(6) as pool:
        values = list(pool.map(lambda _: store.get("key", compute), range(6)))
    assert all(value is values[0] for value in values)
    assert store.dropped == 5
    assert store.get("key", compute) is values[0]  # stored now: no further computation
    assert len(store) == 1


def test_random_load_gives_one_object_for_each_key_and_bounded_extra_work():
    threads, keys, computed = 8, 40, []
    store = KeyedStore()

    def compute(key):
        computed.append(key)
        return (key, object())

    def ask(seed):
        pick = random.Random(seed)
        return [(key, store.get(key, compute)) for key in pick.choices(range(keys), k=500)]

    with ThreadPoolExecutor(threads) as pool:
        answers = [pair for part in pool.map(ask, range(threads)) for pair in part]
    by_key = {}
    for key, value in answers:
        assert value[0] == key
        assert by_key.setdefault(key, value) is value
    assert len(computed) == keys + store.dropped
    assert max(computed.count(key) for key in range(keys)) <= threads


def test_none_and_other_false_values_are_values():
    store, computed = KeyedStore(), []
    for value in (None, 0, ""):
        for _ in range(3):
            assert store.get(("key", value), lambda k: computed.append(k) or k[1]) is value
    assert len(computed) == 3


def test_an_error_is_raised_and_not_stored():
    store = KeyedStore()
    with pytest.raises(ZeroDivisionError):
        store.get(0, lambda key: 1 // key)
    assert len(store) == 0
    assert store.get(0, str) == "0"


def test_compute_may_use_the_store():
    store = KeyedStore()

    def factorial(number):
        return 1 if number < 2 else number * store.get(number - 1, factorial)

    assert store.get(20, factorial) == 2432902008176640000
    assert len(store) == 20


def test_a_discard_is_not_undone_by_a_computation_that_began_before_it():
    store, source = KeyedStore(), {"key": "old"}

    def compute(key):
        value = source[key]
        if value == "old":
            source[key] = "new"
            store.discard(key)
        return value

    assert store.get("key", compute) == "old"  # its caller asked before the change
    assert len(store) == 0
    assert store.get("key", compute) == "new"
    assert store.get("key", compute) == "new"
    store.discard("absent")
