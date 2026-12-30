import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.memory.newest_n import NewestN
from velopt.memory.newest_n.baseline import KeepAll


@pytest.mark.parametrize("limit", [1, 2, 5, 1000])
@pytest.mark.parametrize("times", ["none", "rising", "mixed", "ties"])
def test_it_gives_what_the_complete_history_gives(limit, times):
    pick = random.Random(limit)
    bounded, complete = NewestN(limit), KeepAll(limit)
    for n in range(300):
        at = {
            "none": 0,
            "rising": n,
            "mixed": pick.uniform(0, 100),
            "ties": pick.randrange(4),
        }[times]
        key, item = pick.choice("abc"), {"number": n}  # dictionaries cannot be ordered
        for held in (bounded, complete):
            held.add(key, item, at)
        if n % 20 == 0:
            assert bounded.newest(key) == complete.newest(key)
    for key in "abcd":
        assert bounded.newest(key) == complete.newest(key)
    assert sorted(bounded.keys()) == sorted(complete.keys())
    assert len(bounded) <= 3 * limit and len(complete) == 300


def test_equal_times_are_decided_by_arrival():
    held = NewestN(2)
    for item in ("first", "second", "third"):
        held.add("k", item, at=5)
    assert held.newest("k") == ["third", "second"]


def test_an_item_older_than_all_that_are_kept_is_forgotten():
    held = NewestN(2)
    for item, at in (("new", 10), ("newer", 20), ("late", 1)):
        held.add("k", item, at)
    assert held.newest("k") == ["newer", "new"] and len(held) == 2


def test_the_number_of_keys_is_bounded_and_the_quietest_goes():
    held = NewestN(3, max_keys=2)
    held.add("a", 1)
    held.add("b", 2)
    held.add("a", 3)
    held.add("c", 4)  # b has been quiet for longest
    assert held.keys() == ["a", "c"]
    assert held.newest("a") == [3, 1] and held.newest("b") == []
    for n in range(500):
        held.add(n, n)
    assert held.keys() == [498, 499] and len(held) == 2


def test_even_a_late_item_shows_that_its_key_is_in_use():
    held = NewestN(1, max_keys=2)
    held.add("a", "new", at=9)
    held.add("b", "new", at=9)
    held.add("a", "old", at=1)
    held.add("c", "new", at=9)
    assert held.keys() == ["a", "c"] and held.newest("a") == ["new"]


def test_none_and_equal_items_are_items_like_others():
    held = NewestN(3)
    for item in (None, None, 1):
        held.add(None, item)
    assert held.newest(None) == [1, None, None]


def test_reading_changes_nothing_and_gives_a_copy():
    held = NewestN(3)
    assert held.newest("k") == [] and held.keys() == [] and len(held) == 0
    held.add("k", 1)
    held.newest("k").clear()
    assert held.newest("k") == [1]


@pytest.mark.parametrize("limit", [2, 3])
def test_times_that_cannot_be_compared_are_refused_and_nothing_is_lost(limit):
    held = NewestN(limit)
    for n in range(2):
        held.add("k", n, at=n)
    with pytest.raises(TypeError):
        held.add("k", "bad", at="noon")
    held.add("k", 2, at=2)
    assert held.newest("k") == [2, 1, 0][:limit]


@pytest.mark.parametrize("options", [{"limit": 0}, {"limit": 1, "max_keys": 0}])
def test_bounds_below_one_are_refused(options):
    with pytest.raises(ValueError):
        NewestN(**options)


def test_threads_lose_nothing_that_is_new_enough():
    held, workers = NewestN(50, max_keys=5), 8
    together = threading.Barrier(workers, timeout=5)

    def work(worker):
        together.wait()
        for n in range(200):
            held.add(n % 5, (worker, n), at=n * workers + worker)

    with ThreadPoolExecutor(workers) as threads:
        list(threads.map(work, range(workers), timeout=20))
    for key in range(5):
        expected = sorted(
            ((w, n) for w in range(workers) for n in range(key, 200, 5)),
            key=lambda item: item[1] * workers + item[0],
            reverse=True,
        )[:50]
        assert held.newest(key) == expected
