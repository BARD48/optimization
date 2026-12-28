import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.caching.rolling_prefix import PrefixSummary
from velopt.caching.rolling_prefix.baseline import WholeSummary


class Joined:
    """Joins texts. Order matters, so a wrong combination would show."""

    def __init__(self):
        self.parts = []

    def summarise(self, items):
        self.parts.append(list(items))
        return "".join(items)

    def cache(self, **options):
        return PrefixSummary(self.summarise, lambda a, b: a + b, encode=str.encode, **options)


@pytest.fixture
def joined():
    return Joined()


def test_only_the_new_end_is_processed(joined):
    cache = joined.cache()
    assert cache.of(["a", "b"]) == "ab"
    assert cache.of(["a", "b", "c"]) == "abc"
    assert cache.of(["a", "b", "c", "d", "e"]) == "abcde"
    assert cache.of(["a", "b", "c", "d", "e"]) == "abcde"
    assert joined.parts == [["a", "b"], ["c"], ["d", "e"]]


def test_a_changed_beginning_is_processed_again(joined):
    cache = joined.cache()
    cache.of(["a", "b", "c"])
    assert cache.of(["x", "b", "c"]) == "xbc"
    assert cache.of(["a", "b", "x"]) == "abx"
    assert cache.of(["a", "b"]) == "ab"
    assert cache.of(["b", "a", "c"]) == "bac"
    assert all(len(part) >= 2 for part in joined.parts) and len(joined.parts) == 5


def test_the_longest_known_beginning_is_used(joined):
    cache = joined.cache()
    for length in (1, 3, 2):
        cache.of(list("abcdef")[:length])
    joined.parts.clear()
    assert cache.of(list("abcXYZ")) == "abcXYZ"
    assert joined.parts == [["X", "Y", "Z"]]
    assert cache.of(list("abZ")) == "abZ"
    assert joined.parts[1:] == [["Z"]]


def test_items_do_not_run_into_each_other():
    cache = PrefixSummary(tuple, lambda a, b: a + b, encode=str.encode)
    histories = [("ab", "c"), ("a", "bc"), ("abc",), ("", "abc"), ("abc", ""), ("1:a",), ("a",)]
    for history in histories * 2:
        assert cache.of(history) == history


def test_random_histories_against_full_summaries(joined):
    pick, cache, whole = random.Random(2), joined.cache(max_prefixes=8), WholeSummary("".join)
    given, history = 0, []
    for _ in range(1500):
        action = pick.random()
        if action < 0.8:
            history = [*history, pick.choice("abc")]
        elif action < 0.9:
            history = history[: pick.randrange(len(history) + 1)]
        elif history:
            place = pick.randrange(len(history))
            history = [*history[:place], pick.choice("xyz"), *history[place + 1 :]]
        given += len(history)
        assert cache.of(history) == whole.of(history)
    assert sum(map(len, joined.parts)) < given
    assert len(cache._known) <= 8


def test_an_empty_history(joined):
    cache = joined.cache()
    assert cache.of([]) == "" and cache.of([]) == ""
    assert cache.of(["a"]) == "a"
    assert joined.parts == [[], [], ["a"]]


def test_the_check_accepts_good_and_finds_bad_reducers():
    items = [3, 1, 4, 1, 5]
    good = [
        (sum, lambda a, b: a + b),
        (lambda part: max(part, default=-1), max),
        (frozenset, frozenset.union),
        (lambda part: (sum(part), len(part)), lambda a, b: (a[0] + b[0], a[1] + b[1])),
        (lambda part: tuple(part[:2]), lambda a, b: (a + b)[:2]),
    ]
    for summarise, combine in good:
        cache = PrefixSummary(summarise, combine, encode=str)
        cache.check(items)
        cache.check([])
        cache.check([1])
    average = PrefixSummary(
        lambda part: sum(part) / len(part), lambda a, b: (a + b) / 2, encode=str
    )
    with pytest.raises(ValueError, match="cut after 1 items"):
        average.check(items)


def test_combining_is_associative_for_the_reducers_that_pass():
    pick = random.Random(4)
    for _ in range(100):
        a, b, c = ([pick.randrange(9) for _ in range(pick.randint(1, 4))] for _ in range(3))
        for summarise, combine in ((sum, lambda x, y: x + y), (max, max)):
            x, y, z = summarise(a), summarise(b), summarise(c)
            assert combine(combine(x, y), z) == combine(x, combine(y, z)) == summarise(a + b + c)


def test_prepared_work_is_found_and_the_list_is_copied(joined):
    cache, gate, history = joined.cache(), threading.Event(), ["a", "b"]
    with ThreadPoolExecutor(1) as executor:
        executor.submit(gate.wait, 5)
        prepared = cache.prepare(history, executor)  # cannot start before the gate opens
        history.append("c")
        gate.set()
        assert prepared.result(5) == "ab"
    joined.parts.clear()
    assert cache.of(history) == "abc"
    assert joined.parts == [["c"]]


@pytest.mark.parametrize("broken", ["summarise", "combine", "encode"])
def test_a_failure_stores_nothing(broken):
    fail = [False]

    def guard(name, function):
        def run(*arguments):
            if fail[0] and name == broken:
                raise OSError(name)
            return function(*arguments)

        return run

    cache = PrefixSummary(
        guard("summarise", "".join),
        guard("combine", lambda a, b: a + b),
        encode=guard("encode", str.encode),
    )
    assert cache.of("ab") == "ab"
    fail[0] = True
    with pytest.raises(OSError, match=broken):
        cache.of("abc")
    with ThreadPoolExecutor(1) as executor:
        assert isinstance(cache.prepare("abc", executor).exception(5), OSError)
    fail[0] = False
    assert len(cache._known) == 1 and cache.of("abc") == "abc"


def test_the_least_recently_used_beginning_goes(joined):
    cache = joined.cache(max_prefixes=2)
    cache.of(["a"])
    cache.of(["b"])
    cache.of(["a", "x"])  # uses "a" and pushes out "b"
    joined.parts.clear()
    cache.of(["b"])
    assert joined.parts == [["b"]]
    with pytest.raises(ValueError, match="max_prefixes"):
        joined.cache(max_prefixes=0)


def test_threads_with_histories_of_their_own():
    cache = PrefixSummary("".join, lambda a, b: a + b, encode=str.encode, max_prefixes=10)
    start, wrong = threading.Barrier(5), []

    def work(name):
        history = []
        start.wait(5)
        for _ in range(60):
            history.append(name)
            if cache.of(history) != name * len(history):
                wrong.append(name)

    threads = [threading.Thread(target=work, args=(name,), daemon=True) for name in "abcab"]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not any(thread.is_alive() for thread in threads)
    assert wrong == []
