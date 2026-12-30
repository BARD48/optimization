import random
import threading

import pytest

from velopt.caching.source_checked_hits import GuardedCache, SourceReads, benchmark


class Rights:
    def __init__(self, table):
        self.table, self.asked = table, []

    def __call__(self, caller, sources):
        self.asked.append((caller, frozenset(sources)))
        return {source for source in sources if caller in self.table.get(source, ())}


def listing(*names):
    calls = []

    def compute(reads):
        calls.append(1)
        return tuple(reads.readable(names))

    compute.calls = calls
    return compute


def test_random_rights_that_change_all_the_time():
    """Each answer equals a computation without a cache, whatever was stored before."""
    pick = random.Random(3)
    rights = Rights({source: set() for source in range(8)})
    cache = GuardedCache(rights, max_keys=5, variants=3)
    plans = {key: pick.sample(range(10), 4) for key in range(7)}  # 8 and 9 are unknown
    for _ in range(4000):
        caller, key = pick.randrange(4), pick.randrange(7)
        if pick.random() < 0.1:
            rights.table[pick.randrange(8)] ^= {caller}
        found = cache.get(key, caller, listing(*plans[key]))
        assert found == tuple(s for s in plans[key] if caller in rights.table.get(s, ()))
    stats = cache.stats()
    assert stats["hits"] > 500 and stats["misses"] > 100 and stats["keys"] == 5


def test_a_right_that_was_taken_away_is_a_miss_at_once():
    rights = Rights({"a": {"ann", "bob"}, "b": {"ann", "bob"}})
    cache, compute = GuardedCache(rights), listing("a", "b")
    assert cache.get("k", "ann", compute) == cache.get("k", "bob", compute) == ("a", "b")
    assert len(compute.calls) == 1
    rights.table["b"].remove("bob")
    assert cache.get("k", "bob", compute) == ("a",) and len(compute.calls) == 2
    assert cache.get("k", "ann", compute) == ("a", "b") and len(compute.calls) == 2


def test_a_source_that_nobody_knows_any_more_is_a_miss():
    rights = Rights({"a": {"ann"}, "b": {"ann"}})
    cache, compute = GuardedCache(rights), listing("a", "b")
    cache.get("k", "ann", compute)
    del rights.table["b"]
    assert cache.get("k", "ann", compute) == ("a",) and len(compute.calls) == 2


def test_who_may_read_more_does_not_get_the_poorer_result():
    rights = Rights({"a": {"low", "high"}, "b": {"high"}})
    cache, compute = GuardedCache(rights), listing("a", "b")
    assert cache.get("k", "low", compute) == ("a",)
    assert cache.get("k", "high", compute) == ("a", "b")
    assert cache.get("k", "low", compute) == ("a",) and len(compute.calls) == 2


def test_a_lookup_asks_once_and_for_a_bounded_number():
    rights = Rights({n: {"x", "y"} for n in range(50)})
    cache = GuardedCache(rights, variants=2, max_sources=20)
    cache.get("k", "x", listing(*range(20)))
    rights.asked.clear()
    cache.get("k", "y", listing())
    assert rights.asked == [("y", frozenset(range(20)))]
    big = listing(*range(21))
    cache.get("big", "x", big)
    cache.get("big", "x", big)
    assert len(big.calls) == 2 and cache.stats()["keys"] == 1  # too many sources to be kept


def test_only_some_variants_are_kept_the_latest_first():
    rights = Rights({n: {n} for n in range(5)})
    cache, compute = GuardedCache(rights, variants=2), listing(*range(5))
    for caller in (0, 1, 2):
        assert cache.get("k", caller, compute) == (caller,)
    for caller in (2, 1):
        cache.get("k", caller, compute)
    assert len(compute.calls) == 3
    cache.get("k", 0, compute)
    assert len(compute.calls) == 4


def test_results_without_any_source_are_for_everybody():
    rights = Rights({})
    cache, compute = GuardedCache(rights), listing()
    assert cache.get("k", "a", compute) == cache.get("k", "b", compute) == ()
    assert len(compute.calls) == 1 and rights.asked == []


def test_none_is_a_value_and_forget_drops_a_key():
    cache = GuardedCache(Rights({}))
    calls = []
    for _ in range(2):
        assert cache.get("k", "a", lambda reads: calls.append(1)) is None
    assert len(calls) == 1
    assert cache.forget("k") and not cache.forget("k")
    cache.get("k", "a", lambda reads: calls.append(1))
    assert len(calls) == 2


def test_if_rights_cannot_be_checked_nothing_is_handed_out():
    rights = Rights({"a": {"ann"}})
    cache, compute = GuardedCache(rights), listing("a")
    cache.get("k", "ann", compute)

    def unsure(caller, sources):
        raise OSError("directory is down")

    cache._may_read = unsure
    with pytest.raises(OSError, match="directory"):
        cache.get("k", "ann", compute)
    assert len(compute.calls) == 1


def test_a_failed_computation_stores_nothing():
    cache = GuardedCache(Rights({}))

    def broken(reads):
        raise RuntimeError("no result")

    with pytest.raises(RuntimeError, match="no result"):
        cache.get("k", "a", broken)
    assert cache.stats()["keys"] == 0


def test_reads_report_repeats_once_and_in_order():
    reads = SourceReads(lambda sources: {"b", "a", "never asked"})
    assert reads.readable(["b", "x", "a", "b"]) == ["b", "a"]
    assert reads.readable([]) == []
    assert (reads.used, reads.withheld) == ({"a", "b"}, {"x"})


def test_threads_with_different_rights_never_see_each_others_results():
    rights = Rights({n: {n % 3, (n + 1) % 3} for n in range(6)})
    cache = GuardedCache(rights, max_keys=2, variants=2)
    start, wrong = threading.Barrier(6), []

    def work(number):
        pick = random.Random(number)
        start.wait(5)
        for _ in range(400):
            key, caller = pick.randrange(3), number % 3
            names = (key, key + 1, key + 3)
            expected = tuple(s for s in names if caller in rights.table[s])
            if cache.get(key, caller, listing(*names)) != expected:
                wrong.append((key, caller))

    threads = [threading.Thread(target=work, args=(n,)) for n in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not any(thread.is_alive() for thread in threads) and wrong == []


@pytest.mark.parametrize("name", ["max_keys", "variants", "max_sources"])
def test_limits_must_be_positive(name):
    with pytest.raises(ValueError, match=name):
        GuardedCache(Rights({}), **{name: 0})


def test_fewer_computations_in_the_benchmark():
    case = benchmark.make(40, 300)
    alone, shared = (variant.run(case) for variant in benchmark.SUITE.variants)
    assert alone.answers == shared.answers and shared.computed < alone.computed
