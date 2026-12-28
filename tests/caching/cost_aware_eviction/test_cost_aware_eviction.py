import math
import random
import threading

import pytest

from velopt.caching.cost_aware_eviction import CostCache, benchmark


class Model:
    """The rule written down as plainly as possible: look at all entries for each eviction."""

    def __init__(self, room):
        self.room, self.clock, self.step, self.held = room, 0.0, 0, {}

    def touch(self, key):
        entry = self.held[key]
        self.step += 1
        entry["uses"] += 1
        entry["at"] = self.step
        entry["priority"] = self.clock + entry["uses"] * entry["cost"] / entry["size"]

    def get(self, key):
        if key in self.held:
            self.touch(key)
            return self.held[key]["value"]
        return None

    def set(self, key, value, cost, size):
        uses = self.held.pop(key, {"uses": 0})["uses"]
        if size > self.room:
            return False
        while sum(entry["size"] for entry in self.held.values()) + size > self.room:
            worst = min(self.held, key=lambda k: (self.held[k]["priority"], self.held[k]["at"]))
            self.clock = self.held.pop(worst)["priority"]
        self.held[key] = {"value": value, "cost": cost, "size": size, "uses": uses}
        self.touch(key)
        return True


@pytest.mark.parametrize("seed", range(5))
def test_every_eviction_against_a_plain_model(seed):
    pick = random.Random(seed)
    cache, model = CostCache(20), Model(20)
    for step in range(1500):
        key = pick.randrange(25)
        if pick.random() < 0.6:
            assert cache.get(key) == model.get(key)
        else:
            cost, size = pick.choice([0, 1, 1, 5, 50]), pick.choice([1, 1, 2, 7, 21])
            assert cache.set(key, step, cost=cost, size=size) is model.set(key, step, cost, size)
        assert {k for k in range(25) if k in cache} == set(model.held)
        assert cache.size == sum(entry["size"] for entry in model.held.values()) <= 20


def test_the_cheap_one_goes_although_it_was_used_last():
    cache = CostCache(2)
    cache.set("dear", 1, cost=100)
    cache.set("cheap", 2, cost=1)
    cache.get("cheap")
    cache.set("new", 3, cost=1)
    assert "dear" in cache and "cheap" not in cache


def test_large_values_have_to_be_worth_their_size():
    cache = CostCache(10)
    cache.set("large", 1, cost=10, size=9)
    cache.set("small", 2, cost=5, size=1)
    cache.set("new", 3, cost=1, size=1)
    assert "large" not in cache and "small" in cache


def test_with_equal_worth_the_one_used_longest_ago_goes():
    cache = CostCache(3)
    for key in "abc":
        cache.set(key, key, cost=1)
    cache.set("d", "d", cost=1)
    assert [key in cache for key in "abcd"] == [False, True, True, True]
    free = CostCache(3)
    for key in "abc":
        free.set(key, key, cost=0)
    free.get("a")
    free.set("d", "d", cost=0)
    assert [key in free for key in "abcd"] == [True, False, True, True]


def test_an_expensive_value_that_nobody_uses_goes_in_the_end():
    cache = CostCache(5)
    cache.set("old", 1, cost=100)
    for number in range(1000):
        cache.set(number, number, cost=1)
        if "old" not in cache:
            break
    assert 50 < number < 999


def test_a_value_that_does_not_fit_removes_the_old_one_only():
    cache = CostCache(5)
    cache.set("a", 1, cost=1, size=2)
    cache.set("b", 1, cost=1, size=3)
    assert cache.set("a", 2, cost=9, size=6) is False
    assert "a" not in cache and "b" in cache and cache.size == 3
    assert cache.set("full", 3, cost=1, size=5) and len(cache) == 1
    assert cache.stats()["too_large"] == 1 and cache.stats()["evicted"] == 1


def test_a_replaced_value_keeps_its_uses_and_takes_the_new_size():
    cache = CostCache(4)
    cache.set("a", 1, cost=1, size=3)
    for _ in range(5):
        cache.get("a")
    assert cache.set("a", 2, cost=1, size=1) and cache.size == 1
    cache.set("b", 1, cost=2)
    cache.set("c", 1, cost=2)
    cache.set("d", 1, cost=2)
    cache.set("e", 1, cost=2)
    assert cache.get("a") == 2 and "b" not in cache


@pytest.mark.parametrize(
    "numbers",
    [
        {"cost": -1},
        {"cost": math.nan},
        {"cost": math.inf},
        {"cost": 1, "size": 0},
        {"cost": 1, "size": math.nan},
        {"cost": 1, "size": math.inf},
    ],
)
def test_impossible_numbers_change_nothing(numbers):
    cache = CostCache(5)
    cache.set("a", 1, cost=1)
    with pytest.raises(ValueError, match="cost must"):
        cache.set("a", 2, **numbers)
    assert cache.get("a") == 1 and cache.size == 1


def test_the_heap_does_not_grow_with_the_uses():
    cache = CostCache(10)
    for number in range(10):
        cache.set(number, number, cost=number)
    for step in range(10_000):
        cache.get(step % 10)
        assert len(cache._heap) <= 2 * 10 + 64
    for number in range(10):
        assert cache.pop(number) == number
    assert len(cache) == 0 and cache.size == 0 and cache.pop(1, "gone") == "gone"
    assert cache.set("new", 1, cost=1) and cache.get("new") == 1


@pytest.mark.parametrize("room", [0, -1, math.inf, math.nan])
def test_the_room_must_be_a_real_limit(room):
    with pytest.raises(ValueError, match="max_size"):
        CostCache(room)


def test_threads():
    cache, start, wrong = CostCache(15), threading.Barrier(4), []

    def work(number):
        pick = random.Random(number)
        start.wait(5)
        for _ in range(800):
            key = pick.randrange(30)
            value = cache.get(key)
            if value is None:
                cache.set(key, f"value {key}", cost=key, size=1 + key % 3)
            elif value != f"value {key}":
                wrong.append(key)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not any(thread.is_alive() for thread in threads) and wrong == []
    assert cache.size == sum(1 + key % 3 for key in range(30) if key in cache) <= 15


def test_less_to_make_again_on_the_benchmark_trace():
    trace = benchmark.make(150, 800)
    recent, worthy = (variant.run(trace) for variant in benchmark.SUITE.variants)
    assert recent.answers == worthy.answers and worthy.cost < recent.cost
