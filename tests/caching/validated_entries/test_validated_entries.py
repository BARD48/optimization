import threading

import pytest

from velopt.caching.validated_entries import ValidatedCache
from velopt.caching.validated_entries.baseline import TrustingCache

MISSING = object()


def counts(cache, *names):
    stats = cache.stats()
    return tuple(stats[name] for name in names)


def test_a_useless_result_is_returned_but_not_stored():
    results = iter(["", "", "good", "never asked for"])
    cache = ValidatedCache(useful=bool)
    got = [cache.get_or_compute("k", lambda: next(results)) for _ in range(5)]
    assert got == ["", "", "good", "good", "good"]
    assert counts(cache, "hits", "misses", "refused", "invalid") == (2, 3, 2, 0)


def test_the_usual_way_repeats_it():
    results = iter(["", "good"])
    cache = TrustingCache()
    assert [cache.get_or_compute("k", lambda: next(results)) for _ in range(3)] == [""] * 3


def test_an_entry_that_became_invalid_is_a_miss_and_is_replaced():
    alive = {"a"}
    cache = ValidatedCache(useful=bool, valid=lambda value: value in alive)
    assert cache.get_or_compute("k", lambda: "a") == "a"
    assert cache.get("k") == "a"
    alive.clear()
    assert cache.get("k", MISSING) is MISSING
    assert len(cache) == 0
    alive.add("b")
    assert cache.get_or_compute("k", lambda: "b") == "b"
    assert cache.get("k") == "b"
    assert counts(cache, "hits", "misses", "invalid", "refused") == (2, 3, 1, 0)


def test_a_check_that_raises_means_no():
    def broken(value):
        raise RuntimeError("cannot tell")

    refusing = ValidatedCache(useful=broken)
    assert refusing.get_or_compute("k", lambda: 1) == 1
    assert len(refusing) == 0
    assert counts(refusing, "refused", "check_errors") == (1, 1)

    doubting = ValidatedCache(useful=lambda value: True, valid=broken)
    assert doubting.set("k", 1)
    assert doubting.get("k") is None and len(doubting) == 0
    assert counts(doubting, "invalid", "check_errors") == (1, 1)


def test_an_interrupt_in_a_check_is_not_swallowed():
    def interrupted(value):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        ValidatedCache(useful=interrupted).set("k", 1)


def test_a_refused_result_leaves_the_useful_one():
    cache = ValidatedCache(useful=bool)
    assert cache.set("k", "good")
    assert not cache.set("k", "")
    assert cache.get("k") == "good"


def test_a_failing_computation_stores_nothing():
    cache = ValidatedCache(useful=lambda value: True)
    with pytest.raises(OSError, match="gone"):
        cache.get_or_compute("k", lambda: (_ for _ in ()).throw(OSError("gone")))
    assert len(cache) == 0
    assert cache.get_or_compute("k", lambda: 2) == 2


def test_none_can_be_a_useful_result():
    cache = ValidatedCache(useful=lambda value: value is None)
    calls = []
    for _ in range(3):
        assert cache.get_or_compute("k", lambda: calls.append(1)) is None
    assert calls == [1] and cache.get("k", MISSING) is None


def test_a_result_stored_during_the_check_of_the_old_one_survives():
    cache = None

    def valid(value):
        if value == "old":
            cache.set("k", "new")
            return False
        return True

    cache = ValidatedCache(useful=bool, valid=valid)
    cache.set("k", "old")
    assert cache.get("k") is None
    assert cache.get("k") == "new"


def test_an_entry_removed_during_its_check_is_still_returned():
    cache = None

    def valid(value):
        cache.set("other", 1)  # pushes "k" out
        return True

    cache = ValidatedCache(useful=lambda value: True, valid=valid, max_entries=1)
    cache.set("k", "value")
    assert cache.get("k") == "value"
    assert cache.get("other") == 1


def test_the_least_recently_used_result_goes_first():
    cache = ValidatedCache(useful=lambda value: True, max_entries=2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.get("a")
    cache.set("c", 3)
    assert [cache.get(key) for key in "abc"] == [1, None, 3]
    with pytest.raises(ValueError, match="max_entries"):
        ValidatedCache(useful=bool, max_entries=0)


def test_many_threads_never_get_an_invalid_result():
    alive = {"value": 0}
    cache = ValidatedCache(
        useful=lambda value: True, valid=lambda value: value[1] >= alive["value"], max_entries=5
    )
    start, forward, wrong = threading.Barrier(6), threading.Lock(), []

    def work(seed):
        start.wait(5)
        for step in range(800):
            key = (seed + step) % 8
            before = alive["value"]
            got = cache.get_or_compute(key, lambda key=key: (key, alive["value"]))
            if got[0] != key or got[1] < before:
                wrong.append(got)
            if step % 50 == 0:
                with forward:
                    alive["value"] += 1

    threads = [threading.Thread(target=work, args=(seed,), daemon=True) for seed in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert not any(thread.is_alive() for thread in threads)
    assert wrong == [] and len(cache) <= 5
    stats = cache.stats()
    assert stats["hits"] + stats["misses"] == 6 * 800
