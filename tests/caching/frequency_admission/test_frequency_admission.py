import os
import random
import subprocess
import sys
import threading
from collections import Counter

import pytest

from velopt.caching.frequency_admission import FrequencyCache, benchmark, optimized


def use(cache, key):
    value = cache.get(key)
    if value is None:
        value = ("value of", key)
        cache.set(key, value)
    return value


@pytest.mark.parametrize("size", [2, 3, 10, 250])
def test_values_are_right_and_the_bound_holds(size):
    pick = random.Random(size)
    cache = FrequencyCache(size)
    for _ in range(3000):
        key = min(int(pick.paretovariate(0.5)), 5000)
        assert use(cache, key) == ("value of", key)
        assert len(cache) <= size
        if pick.random() < 0.02:
            cache.pop(key)
            assert cache.get(key) is None
    assert not set(cache._window) & set(cache._main)
    stats = cache.stats()
    assert stats["hits"] and stats["entries"] == len(cache)


def test_a_new_value_replaces_the_old_one_wherever_it_is():
    cache = FrequencyCache(3)
    for key in "abc":
        cache.get(key)
        cache.set(key, 1)
        cache.set(key, 2)
        assert cache.get(key) == 2
    for key in "abc":
        cache.set(key, 3)
        assert cache.get(key) in (3, None)
        assert len(cache) <= 3


def test_favourites_survive_a_pass_over_many_others():
    cache = FrequencyCache(50)
    for _ in range(4):
        for key in range(40):
            use(cache, key)
    for key in range(1000, 1400):
        use(cache, key)
    assert all(cache.get(key) is not None for key in range(40))
    assert cache.stats()["refused"] > 300


def test_new_favourites_get_in_after_a_while():
    cache = FrequencyCache(50)
    for _ in range(20):
        for key in range(50):
            use(cache, key)
    for _ in range(40):
        for key in range(100, 140):
            use(cache, key)
    assert sum(cache.get(key) is not None for key in range(100, 140)) >= 35


def test_the_sketch_never_counts_too_low_before_it_fades():
    pick = random.Random(4)
    sketch, true = optimized._Sketch(200, seed=1), Counter()
    for _ in range(1999):  # one less than the period
        key = b"%d" % min(int(pick.paretovariate(0.6)), 900)
        sketch.add(key)
        true[key] += 1
    assert all(sketch.estimate(key) >= min(count, 15) for key, count in true.items())
    exact = sum(sketch.estimate(key) == min(count, 15) for key, count in true.items())
    assert exact > 0.9 * len(true)
    before = {key: sketch.estimate(key) for key in true}
    size = len(sketch._counts)
    sketch.add(b"one more")
    assert sketch._counted == 1000 and len(sketch._counts) == size
    assert all(sketch.estimate(key) == count // 2 for key, count in before.items())


def test_the_same_requests_give_the_same_hits_in_another_process():
    code = (
        "import random\n"
        "from velopt.caching.frequency_admission import FrequencyCache\n"
        "pick, cache = random.Random(1), FrequencyCache(30, seed=5)\n"
        "for _ in range(2000):\n"
        "    key = f'k{min(int(pick.paretovariate(0.5)), 500)}'\n"
        "    if cache.get(key) is None: cache.set(key, 1)\n"
        "print(cache.stats())\n"
    )
    printed = set()
    for seed in ("1", "2"):  # Python's own hash of a text differs between these two
        done = subprocess.run(
            [sys.executable, "-c", code],
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        )
        printed.add(done.stdout)
    assert len(printed) == 1 and "hits" in printed.pop()


def test_kinds_of_keys():
    cache = FrequencyCache(10)
    for key in ("1", b"1", 1, "\ud800", -5, ""):
        cache.get(key)
        cache.set(key, key)
    with pytest.raises(TypeError, match="encode"):
        cache.get(("a", 1))
    with pytest.raises(TypeError, match="encode"):
        cache.set(("a", 1), 2)
    assert len(cache) == 6
    pairs = FrequencyCache(10, encode=lambda key: repr(key).encode())
    assert use(pairs, ("a", 1)) == ("value of", ("a", 1))


def test_threads():
    cache, wrong, start = FrequencyCache(20), [], threading.Barrier(4)

    def work(number):
        pick = random.Random(number)
        start.wait(5)
        for _ in range(500):
            key = min(int(pick.paretovariate(0.5)), 200)
            if use(cache, key) != ("value of", key) or len(cache) > 20:
                wrong.append(key)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not any(thread.is_alive() for thread in threads) and wrong == []
    stats = cache.stats()
    assert stats["hits"] + stats["misses"] == 2000


def test_impossible_settings_are_refused():
    with pytest.raises(ValueError, match="max_entries"):
        FrequencyCache(1)
    for seed in (-1, 2**64):
        with pytest.raises(ValueError, match="seed"):
            FrequencyCache(10, seed=seed)


def test_more_hits_on_a_skewed_trace_with_scans():
    trace = benchmark.make(3_000, 1_000)
    recency, frequency = (variant.run(trace) for variant in benchmark.SUITE.variants)
    assert recency.answers == frequency.answers and frequency.hits > recency.hits
