import random
import threading

import pytest

from velopt.caching.ttl_cache import TTLCache
from velopt.caching.ttl_cache.baseline import DictCache

MISSING = object()


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def test_an_entry_lives_until_its_deadline_and_not_at_it(clock):
    cache = TTLCache(10, 5, clock=clock)
    cache.set("a", 1)
    clock.now += 4.999
    assert cache.get("a") == 1
    clock.now = 105.0
    assert cache.get("a", MISSING) is MISSING
    assert len(cache) == 0


def test_reading_does_not_prolong_but_replacing_does(clock):
    cache = TTLCache(10, 5, clock=clock)
    cache.set("a", 1)
    clock.now += 3
    assert cache.get("a") == 1
    clock.now += 3
    assert cache.get("a") is None
    cache.set("a", 2)
    clock.now += 3
    cache.set("a", 3)
    clock.now += 3
    assert cache.get("a") == 3


def test_none_and_other_false_values_are_values(clock):
    cache = TTLCache(10, 5, clock=clock)
    for value in (None, 0, "", False, []):
        cache.set("k", value)
        assert cache.get("k", MISSING) is value
        assert cache.pop("k", MISSING) is value
        assert cache.pop("k", MISSING) is MISSING


def test_the_least_recently_used_entry_goes(clock):
    cache = TTLCache(3, 50, clock=clock)
    for key in "abc":
        cache.set(key, key)
    cache.get("a")
    cache.set("d", "d")
    assert [cache.get(key) for key in "abcd"] == ["a", None, "c", "d"]
    assert cache.stats()["evicted"] == 1


def test_expired_entries_go_before_live_ones(clock):
    cache = TTLCache(3, 50, clock=clock)
    cache.set("old", 1)
    cache.set("short", 2, ttl=1)
    cache.set("new", 3)
    cache.get("short")  # the most recently used one, and yet the first to go
    clock.now += 2
    cache.set("next", 4)
    assert cache.get("old") == 1 and cache.get("new") == 3 and cache.get("next") == 4
    assert cache.stats() == {"entries": 3, "hits": 4, "misses": 0, "expired": 1, "evicted": 0}


def test_a_shorter_and_an_endless_lifetime(clock):
    cache = TTLCache(3, 5, clock=clock)
    cache.set("a", 1, ttl=1)
    cache.set("b", 2, ttl=float("inf"))
    clock.now += 1
    assert cache.get("a") is None
    clock.now += 1e9
    assert cache.get("b") == 2


def test_replacing_a_short_entry_by_a_long_one_is_not_undone_by_the_old_deadline(clock):
    cache = TTLCache(2, 100, clock=clock)
    cache.set("a", 1, ttl=1)
    cache.set("a", 2)
    clock.now += 2
    assert len(cache) == 1 and cache.get("a") == 2


def test_random_operations_against_a_simple_model(clock):
    pick = random.Random(4)
    for _ in range(20):
        size = pick.randint(1, 6)
        cache, model = TTLCache(size, 10, clock=clock), {}  # model: key -> (value, deadline)
        for step in range(300):
            clock.now += pick.choice((0, 0, 1, 4))
            key, action = pick.randrange(9), pick.random()
            model = {k: v for k, v in model.items() if v[1] > clock.now}
            if action < 0.5:
                expected = model.get(key, (MISSING,))[0]
                assert cache.get(key, MISSING) is expected
                if key in model:
                    model[key] = model.pop(key)
            elif action < 0.9:
                lifetime = pick.choice((None, 3, 30))
                cache.set(key, step, ttl=lifetime)
                model.pop(key, None)
                if len(model) == size:
                    del model[next(iter(model))]
                model[key] = (step, clock.now + (lifetime or 10))
            else:
                assert cache.pop(key, MISSING) == model.pop(key, (MISSING,))[0]
            assert len(cache) == len(model) <= size


def test_the_heap_stays_bounded_when_one_key_is_written_again_and_again(clock):
    cache = TTLCache(4, 5, clock=clock)
    for number in range(1000):
        cache.set("same", number)
        assert len(cache._deadlines) <= 2 * 4 + 16
    assert cache.get("same") == 999


def test_clear_forgets_the_entries_and_keeps_the_counters(clock):
    cache = TTLCache(4, 5, clock=clock)
    cache.set("a", 1)
    cache.get("a")
    cache.clear()
    assert cache.get("a") is None
    assert cache.stats() == {"entries": 0, "hits": 1, "misses": 1, "expired": 0, "evicted": 0}


@pytest.mark.parametrize("arguments", [(0, 1), (-1, 1), (1, 0), (1, -1), (1, float("nan"))])
def test_wrong_limits_are_refused(arguments):
    with pytest.raises(ValueError, match="must be"):
        TTLCache(*arguments)


@pytest.mark.parametrize("ttl", [0, -1, float("nan")])
def test_a_wrong_lifetime_is_refused_and_leaves_the_old_value(ttl, clock):
    cache = TTLCache(2, 5, clock=clock)
    cache.set("a", 1)
    with pytest.raises(ValueError, match="ttl"):
        cache.set("a", 2, ttl=ttl)
    assert cache.get("a") == 1


def test_a_finaliser_that_uses_the_cache_does_not_lock_up(clock):
    cache = TTLCache(1, 5, clock=clock)

    class Tidy:
        def __del__(self):
            cache.get("anything")

    def fill():
        cache.set("a", Tidy())
        cache.set("b", 1)

    worker = threading.Thread(target=fill, daemon=True)
    worker.start()
    worker.join(5)
    assert not worker.is_alive() and cache.get("b") == 1


def test_many_threads_keep_the_bound_and_never_get_a_foreign_value():
    cache = TTLCache(16, 60)
    start = threading.Barrier(8)
    wrong = []

    def work(seed):
        pick = random.Random(seed)
        start.wait(5)
        for _ in range(600):
            key = pick.randrange(40)
            value = cache.get(key)
            if value not in (None, key * 7):
                wrong.append((key, value))
            cache.set(key, key * 7)
            if pick.random() < 0.05:
                cache.pop(key)
            if len(cache) > 16:
                wrong.append("too many")

    threads = [threading.Thread(target=work, args=(seed,), daemon=True) for seed in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert not any(thread.is_alive() for thread in threads)
    assert wrong == []


def test_the_dictionary_keeps_what_nobody_asks_for(clock):
    plain, bounded = DictCache(5, clock=clock), TTLCache(10, 5, clock=clock)
    for key in range(500):
        clock.now += 1
        plain.set(key, key)
        bounded.set(key, key)
    assert len(plain) == 500 and len(bounded) <= 10
    assert plain.get(0) is bounded.get(0) is None
