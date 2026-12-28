import random
import threading

import pytest

from velopt.caching.weighted_cache import WeightedCache
from velopt.caching.weighted_cache.baseline import CountedCache

MISSING = object()


def held(cache):
    """Recount what is really inside."""
    return sum(cache._weigh(value) for value, _ in cache._entries.values())


def test_the_least_recently_used_values_make_room():
    cache = WeightedCache(10, weigh=len)
    cache.set("a", b"1234")
    cache.set("b", b"1234")
    cache.get("a")
    assert cache.set("c", b"123")
    assert cache.get("b") is None
    assert (cache.get("a"), cache.get("c"), cache.weight) == (b"1234", b"123", 7)


def test_one_value_may_take_the_whole_budget_and_not_a_byte_more():
    cache = WeightedCache(10, weigh=len)
    cache.set("small", b"1")
    assert cache.set("full", b"x" * 10)
    assert (len(cache), cache.weight) == (1, 10)
    assert not cache.set("over", b"x" * 11)
    assert cache.get("full") == b"x" * 10
    assert cache.stats() == {
        "entries": 1,
        "weight": 10,
        "hits": 1,
        "misses": 0,
        "evicted": 1,
        "too_heavy": 1,
    }


def test_a_value_over_the_budget_does_not_leave_the_old_one_behind():
    cache = WeightedCache(10, weigh=len)
    cache.set("k", b"old")
    assert not cache.set("k", b"new" * 10)
    assert cache.get("k") is None
    assert cache.weight == 0


def test_replacing_changes_the_weight_by_the_difference():
    cache = WeightedCache(10, weigh=len)
    cache.set("other", b"12")
    for size in (8, 1, 5, 0, 8):
        assert cache.set("k", b"x" * size)
        assert cache.weight == size + 2
    assert cache.get("other") == b"12"  # replacing never needed its room


def test_weightless_values_are_bounded_by_the_count():
    cache = WeightedCache(1, weigh=len, max_entries=3)
    for number in range(10):
        cache.set(number, b"")
    assert len(cache) == 3 and cache.weight == 0
    assert cache.get(9) == b"" and cache.get(6, MISSING) is MISSING


def test_none_is_a_value():
    cache = WeightedCache(5, weigh=lambda value: 1)
    cache.set("k", None)
    assert cache.get("k", MISSING) is None
    assert cache.pop("k", MISSING) is None
    assert cache.pop("k", MISSING) is MISSING


def test_the_total_is_right_and_never_above_the_budget():
    pick = random.Random(7)
    most = []
    cache = WeightedCache(100, weigh=len, max_entries=12)
    for _ in range(5000):
        key, action = pick.randrange(20), pick.random()
        if action < 0.7:
            cache.set(key, b"x" * pick.choice((0, 1, 7, 30, 99, 100, 101, 500)))
        elif action < 0.9:
            cache.pop(key)
        elif action < 0.99:
            cache.get(key)
        else:
            cache.clear()
        assert cache.weight == held(cache) <= 100
        assert len(cache) <= 12
        most.append(cache.weight)
    assert max(most) == 100


@pytest.mark.parametrize("failure", ["raises", "negative"])
def test_a_weigher_that_fails_changes_nothing(failure):
    def weigh(value):
        if value == b"bad":
            if failure == "raises":
                raise RuntimeError("no idea")
            return -1
        return len(value)

    cache = WeightedCache(10, weigh=weigh)
    cache.set("k", b"good")
    with pytest.raises((RuntimeError, ValueError), match=r"no idea|not negative"):
        cache.set("k", b"bad")
    assert cache.get("k") == b"good" and cache.weight == 4


@pytest.mark.parametrize(("weight", "entries"), [(0, None), (-5, None), (1, 0), (1, -1)])
def test_wrong_limits_are_refused(weight, entries):
    with pytest.raises(ValueError, match="at least 1"):
        WeightedCache(weight, weigh=len, max_entries=entries)


def test_many_threads_keep_the_budget():
    cache = WeightedCache(1000, weigh=len, max_entries=50)
    start, wrong = threading.Barrier(6), []

    def work(seed):
        pick = random.Random(seed)
        start.wait(5)
        for _ in range(800):
            key = pick.randrange(60)
            cache.set(key, bytes([key]) * pick.randrange(120))
            if cache.stats()["weight"] > 1000:
                wrong.append("over")
            if set(cache.get(key + 1, b"")) - {key + 1}:
                wrong.append("foreign")

    threads = [threading.Thread(target=work, args=(seed,), daemon=True) for seed in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert not any(thread.is_alive() for thread in threads)
    assert wrong == [] and cache.weight == held(cache)


def test_a_count_limit_does_not_bound_the_bytes():
    counted, weighted = CountedCache(10), WeightedCache(1000, weigh=len)
    for number in range(10):
        counted.set(number, b"x" * 900)
        weighted.set(number, b"x" * 900)
    assert sum(len(counted.get(number)) for number in range(10)) == 9000
    assert weighted.weight == 900
