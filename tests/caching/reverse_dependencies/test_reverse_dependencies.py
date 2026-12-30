import random
import threading

import pytest

from velopt.caching.reverse_dependencies import DependentsIndex, benchmark


def pairs(cache):
    """Both directions as pairs of key and source; they must be the same."""
    forth = {(key, source) for key, entry in cache._entries.items() for source in entry.sources}
    back = {(key, source) for source, keys in cache._dependents.items() for key in keys}
    assert forth == back and all(cache._dependents.values())
    return forth


def made_of(contents, *sources):
    def compute(log):
        for source in sources:
            log.on(source)
        return tuple(contents[source] for source in sources)

    return compute


def test_random_traces_are_never_out_of_date_and_both_directions_agree():
    pick = random.Random(1)
    for _ in range(15):
        contents = [0] * 8
        cache = DependentsIndex(max_entries=pick.choice([1, 3, 20]))
        needs = [pick.sample(range(8), pick.randrange(5)) for _ in range(6)]
        for _ in range(300):
            action = pick.random()
            if action < 0.7:
                key = pick.randrange(6)
                expected = tuple(contents[source] for source in needs[key])
                assert cache.get(key, made_of(contents, *needs[key])) == expected
            elif action < 0.95:
                source = pick.randrange(9)
                if source < 8:
                    contents[source] += 1
                concerned = {key for key, own in pairs(cache) if own == source}
                assert cache.changed(source) == len(concerned)
            else:
                key = pick.randrange(7)
                present = key in cache._entries
                assert cache.forget(key) is present and key not in cache._entries
            assert len(cache._entries) <= cache._max_entries
            pairs(cache)
        assert cache.stats()["hits"] > 0


def test_only_the_dependents_go():
    contents = {"a": 1, "b": 2, "c": 3}
    cache = DependentsIndex()
    cache.get("ab", made_of(contents, "a", "b"))
    cache.get("bc", made_of(contents, "b", "c"))
    cache.get("none", made_of(contents))
    assert cache.changed("a") == 1 and cache.changed("a") == 0 and cache.changed("unknown") == 0
    assert set(cache._entries) == {"bc", "none"} and pairs(cache) == {("bc", "b"), ("bc", "c")}
    assert cache.changed("b") == 1 and pairs(cache) == set()
    assert cache.stats() == {
        "entries": 1,
        "sources": 0,
        "hits": 0,
        "misses": 3,
        "dropped": 2,
        "outdated": 0,
    }


@pytest.mark.parametrize("notice", ["changed", "forget"])
def test_a_change_during_the_computation_keeps_the_value_out(notice):
    contents, cache = {"a": 1}, DependentsIndex()

    def compute(log):
        log.on("a")
        value = contents["a"]
        contents["a"] = 2  # somebody else writes now
        cache.changed("a") if notice == "changed" else cache.forget("k")
        return value

    assert cache.get("k", compute) == 1
    assert cache.stats()["entries"] == 0 and cache.stats()["outdated"] == 1
    assert cache.get("k", made_of(contents, "a")) == (2,)
    assert cache.stats()["entries"] == 1 and cache._running == {}


def test_a_change_before_the_source_was_read_does_no_harm():
    contents, cache = {"a": 1, "b": 1}, DependentsIndex()

    def compute(log):
        contents["a"] = 2
        cache.changed("a")  # nothing was read from it so far
        log.on("a")
        return contents["a"]

    assert cache.get("k", compute) == 2 and cache.stats()["entries"] == 1


def test_eviction_takes_the_sources_along():
    cache = DependentsIndex(max_entries=2)
    contents = dict.fromkeys(range(100), 0)
    for number in range(100):
        cache.get(number, made_of(contents, number, (number + 1) % 100))
        if number > 1:
            cache.get(number - 1, made_of(contents))  # a hit, so it is the one that stays
    assert len(cache._entries) == 2 and len(cache._dependents) <= 4
    pairs(cache)


def test_a_second_computation_of_the_same_key_replaces_the_first_one():
    contents, cache = {"a": 1, "b": 2}, DependentsIndex()

    def outer(log):
        log.on("a")
        cache.get("k", made_of(contents, "b"))  # another caller is quicker
        return "outer"

    assert cache.get("k", outer) == "outer"
    assert pairs(cache) == {("k", "a")}
    assert cache.changed("b") == 0 and cache.changed("a") == 1


def test_too_many_sources_are_not_kept():
    contents = dict.fromkeys(range(10), 0)
    cache = DependentsIndex(max_sources=9)
    cache.get("ten", made_of(contents, *range(10)))
    cache.get("nine", made_of(contents, *range(9)))
    assert set(cache._entries) == {"nine"} and len(cache._dependents) == 9


def test_an_error_stores_nothing_and_leaves_nothing_running():
    cache = DependentsIndex()

    def broken(log):
        log.on("a")
        raise OSError("no connection")

    with pytest.raises(OSError, match="no connection"):
        cache.get("k", broken)
    assert cache._running == {} and cache._dependents == {} and cache.changed("a") == 0


def test_none_is_a_value():
    cache, calls = DependentsIndex(), []
    for _ in range(2):
        assert cache.get("k", lambda log: calls.append(1)) is None
    assert len(calls) == 1


def test_readers_and_writers_in_threads():
    """After its change was reported, nobody may get an older value."""
    contents, cache = [0] * 4, DependentsIndex(max_entries=3)
    done, start, wrong = [0] * 4, threading.Barrier(6), []

    def write(source):
        start.wait(5)
        for number in range(1, 300):
            contents[source] = number
            cache.changed(source)
            done[source] = number

    def read():
        pick = random.Random(threading.get_ident())
        start.wait(5)
        for _ in range(500):
            source = pick.randrange(4)
            at_least = done[source]
            (value, _) = cache.get(source, made_of(contents, source, (source + 1) % 4))
            if value < at_least:
                wrong.append((source, value, at_least))

    threads = [threading.Thread(target=write, args=(n,)) for n in range(4)]
    threads += [threading.Thread(target=read) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not any(thread.is_alive() for thread in threads) and wrong == []
    pairs(cache)


@pytest.mark.parametrize("options", [{"max_entries": 0}, {"max_sources": 0}])
def test_limits_must_be_positive(options):
    with pytest.raises(ValueError, match="at least 1"):
        DependentsIndex(**options)


def test_the_benchmark_compares_nothing_at_its_hits():
    traffic = benchmark.make(30, 2_000)
    checked, dropped = (variant.run(traffic) for variant in benchmark.SUITE.variants)
    assert checked.answers == dropped.answers and checked.computed == dropped.computed
    assert dropped.compared == 0 < checked.compared
