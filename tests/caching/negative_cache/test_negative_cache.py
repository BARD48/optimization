import random
import threading

import pytest

from velopt.caching.negative_cache import Absent, NegativeCache
from velopt.caching.negative_cache.baseline import HitsOnlyCache


class Source:
    def __init__(self, **values):
        self.values = values
        self.now = 0.0
        self.loads = 0
        self.error = None

    def cache(self, **options):
        options = {"ttl": 100, "absent_ttl": 10, **options}
        return NegativeCache(clock=lambda: self.now, **options)

    def loader(self, key):
        def load():
            self.loads += 1
            if self.error:
                raise self.error
            if key not in self.values:
                raise Absent(key)
            return self.values[key]

        return load

    def ask(self, cache, key):
        try:
            return cache.get(key, self.loader(key))
        except Absent:
            return "absent"


def test_an_absence_is_remembered_for_its_own_shorter_time():
    source = Source(a=1)
    cache = source.cache()
    assert [source.ask(cache, "x") for _ in range(5)] == ["absent"] * 5
    assert source.ask(cache, "a") == 1
    assert source.loads == 2
    source.now = 9.9
    source.ask(cache, "x")
    assert source.loads == 2
    source.now = 10
    assert source.ask(cache, "x") == "absent" and source.loads == 3
    source.now = 99
    assert source.ask(cache, "a") == 1 and source.loads == 3
    source.now = 100
    assert source.ask(cache, "a") == 1 and source.loads == 4


def test_the_usual_way_asks_each_time():
    source = Source()
    cache = HitsOnlyCache(ttl=100)
    for _ in range(5):
        assert source.ask(cache, "x") == "absent"
    assert source.loads == 5


@pytest.mark.parametrize("error", [TimeoutError("slow"), KeyError("x"), KeyboardInterrupt()])
def test_a_failure_is_not_absence(error):
    source = Source(a=1)
    cache = source.cache()
    source.error = error
    with pytest.raises(type(error)):
        cache.get("a", source.loader("a"))
    source.error = None
    assert source.ask(cache, "a") == 1
    assert cache.stats() == {"values": 1, "absent": 0, "hits": 0, "absent_hits": 0, "loads": 2}
    assert not cache._loading


def test_a_failure_does_not_prolong_or_end_an_absence():
    source = Source()
    cache = source.cache()
    source.ask(cache, "x")
    source.now = 10
    source.error = TimeoutError()
    with pytest.raises(TimeoutError):
        source.ask(cache, "x")
    source.error, source.values = None, {"x": 5}
    assert source.ask(cache, "x") == 5


def test_storing_the_value_ends_the_absence_at_once():
    source = Source()
    cache = source.cache()
    source.ask(cache, "x")
    cache.set("x", 7)
    assert source.ask(cache, "x") == 7 and source.loads == 1
    assert cache.stats()["absent"] == 0


def test_forget_removes_both_kinds():
    source = Source(a=1)
    cache = source.cache()
    source.ask(cache, "a")
    source.ask(cache, "x")
    source.values = {"x": 2}
    cache.forget("a")
    cache.forget("x")
    cache.forget("never seen")
    assert (source.ask(cache, "a"), source.ask(cache, "x")) == ("absent", 2)


def test_none_is_a_value_and_not_an_absence():
    source = Source(a=None)
    cache = source.cache()
    assert source.ask(cache, "a") is None and source.ask(cache, "a") is None
    assert source.loads == 1


def test_missing_keys_cannot_push_out_found_values():
    source = Source(a=1, b=2, c=3)
    cache = source.cache(max_entries=2, max_absent=3)
    source.ask(cache, "a")
    source.ask(cache, "b")
    for number in range(50):
        source.ask(cache, number)
    stats = cache.stats()
    assert (stats["values"], stats["absent"]) == (2, 3)
    before = source.loads
    source.ask(cache, "a")
    source.ask(cache, 49)
    assert source.loads == before
    source.ask(cache, "c")  # pushes out b, the one that was not used for longer
    source.ask(cache, "a")
    assert source.loads == before + 1


def load_during(cache, key, meanwhile, result):
    """A load that has read its answer before ``meanwhile`` happens and returns it afterwards."""

    def load():
        meanwhile()
        if isinstance(result, BaseException):
            raise result
        return result

    return cache.get(key, load)


def test_a_value_written_during_a_load_is_not_hidden_by_its_absence():
    source = Source()
    cache = source.cache()
    with pytest.raises(Absent):
        load_during(cache, "x", lambda: cache.set("x", "new"), Absent("x"))
    assert source.ask(cache, "x") == "new"


def test_an_older_value_does_not_replace_a_newer_one():
    source = Source()
    cache = source.cache()
    assert load_during(cache, "x", lambda: cache.set("x", "new"), "old") == "old"
    assert source.ask(cache, "x") == "new"


def test_a_load_that_began_before_forget_is_not_stored():
    source = Source(x="new")
    cache = source.cache()
    assert load_during(cache, "x", lambda: cache.forget("x"), "old") == "old"
    assert source.ask(cache, "x") == "new"


def test_a_write_of_another_key_does_not_matter():
    source = Source()
    cache = source.cache()
    with pytest.raises(Absent):
        load_during(cache, "x", lambda: cache.set("y", 1), Absent("x"))
    assert cache.stats()["absent"] == 1


def test_a_load_that_starts_after_the_write_counts_again():
    source = Source(x="first")
    cache = source.cache()

    def meanwhile():
        cache.forget("x")
        source.ask(cache, "x")  # a second load, begun after the change

    assert load_during(cache, "x", meanwhile, "old") == "old"
    assert cache.get("x", lambda: "not asked") == "first"


@pytest.mark.parametrize(
    "options",
    [{"ttl": 0}, {"absent_ttl": -1}, {"max_entries": 0}, {"max_absent": 0}, {"ttl": float("nan")}],
)
def test_wrong_limits_are_refused(options):
    with pytest.raises(ValueError, match="must be"):
        Source().cache(**options)


def test_many_threads_see_only_right_answers():
    source = Source(**{str(number): number for number in range(0, 40, 2)})
    cache = NegativeCache(ttl=60, absent_ttl=60, max_entries=10, max_absent=10)
    start, wrong = threading.Barrier(6), []

    def work(seed):
        pick = random.Random(seed)
        start.wait(5)
        for _ in range(1500):
            number = pick.randrange(40)
            answer = source.ask(cache, str(number))
            if answer != ("absent" if number % 2 else number):
                wrong.append((number, answer))

    threads = [threading.Thread(target=work, args=(seed,), daemon=True) for seed in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert not any(thread.is_alive() for thread in threads)
    assert wrong == [] and not cache._loading
    assert cache.stats()["values"] <= 10 and cache.stats()["absent"] <= 10
