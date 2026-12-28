import random
import threading

import pytest

from velopt.caching.old_layout_read_through import LayoutMigration
from velopt.caching.old_layout_read_through.baseline import EmptyStart


class Watched(dict):
    """An old place that records what is written to it."""

    writes = 0

    def __setitem__(self, key, value):
        self.writes += 1
        super().__setitem__(key, value)


def old_places(**entries):
    return Watched({f"v1:{key}": entry for key, entry in entries.items()})


def convert(key, entry):
    if entry.startswith("other"):
        return None
    if entry.startswith("bad"):
        raise ValueError(entry)
    return entry.upper()


def migration(old, new=None, **options):
    options = {"old_key": lambda key: f"v1:{key}", "convert": convert, "budget": 100, **options}
    return LayoutMigration({} if new is None else new, old, **options)


def test_a_miss_carries_the_old_entry_over_once():
    old, new, converted = old_places(a="one", b="two"), {}, []

    def counting(key, entry):
        converted.append(key)
        return convert(key, entry)

    cache = migration(old, new, convert=counting)
    assert [cache.get("a") for _ in range(3)] == ["ONE"] * 3
    assert converted == ["a"] and new == {"a": "ONE"} and old == {"v1:b": "two"}
    assert old.writes == 0
    assert cache.get("nothing") is None
    assert cache.stats() == {
        "hits": 2,
        "carried_over": 1,
        "misses": 1,
        "not_the_same": 0,
        "damaged": 0,
    }


def test_only_an_entry_that_means_the_same_is_used():
    old = old_places(a="other")
    cache = migration(old)
    assert cache.get("a") is None
    assert old == {"v1:a": "other"}  # it may be right for another key
    assert cache.stats()["not_the_same"] == 1


def test_a_damaged_entry_is_a_miss_and_is_removed():
    old = old_places(a="bad", b="two")
    cache = migration(old)
    assert cache.get("a") is None and cache.get("a") is None
    assert old == {"v1:b": "two"} and cache.weight == 3
    assert cache.stats()["damaged"] == 1 and cache.stats()["misses"] == 2


def test_an_entry_that_cannot_be_read_is_a_miss():
    class Broken(Watched):
        def __getitem__(self, key):
            raise OSError("bad sector")

    cache = migration(Broken({"v1:a": "one"}))
    assert cache.get("a") is None and cache.stats()["damaged"] == 1 and cache.weight == 0


def test_a_key_without_an_old_place():
    cache = migration(old_places(a="one"), old_key=lambda key: None)
    assert cache.get("a") is None
    cache.set("a", "new")
    cache.delete("a")
    assert cache.get("a") is None and cache.weight == 3


def test_a_newer_value_is_never_replaced_by_the_old_one():
    old, new = old_places(a="one"), {}
    cache = migration(old, new, budget=6)
    cache.set("a", "NEWER")
    assert old == {} and cache.get("a") == "NEWER"
    cache.set("b", "123456")  # pushes "a" out
    assert new == {"b": "123456"} and cache.get("a") is None


def test_deleting_forgets_both():
    old = old_places(a="one", b="two")
    cache = migration(old)
    cache.get("a")
    cache.delete("a")
    cache.delete("b")
    cache.delete("c")
    assert cache.get("a") is None and cache.get("b") is None
    assert old == {} and cache.weight == 0 and not cache.active


def test_one_budget_covers_both_places_and_old_entries_go_first():
    old, new = old_places(a="aaaa", b="bbbb"), {"x": "xx"}
    cache = migration(old, new, budget=12)
    assert cache.weight == 10
    cache.set("y", "yyy")
    assert old == {"v1:b": "bbbb"} and new == {"x": "xx", "y": "yyy"} and cache.weight == 9
    cache.set("z", "zzzzzzz")
    assert old == {} and set(new) == {"x", "y", "z"} and cache.weight == 12
    assert cache.get("x") == "xx"
    cache.set("w", "w")  # "y" was not used for longest
    assert set(new) == {"x", "z", "w"} and cache.weight == 10


def test_a_budget_that_is_too_small_from_the_start_is_kept_to():
    old, new = old_places(a="aaaa", b="bbbb"), {"x": "xxx", "y": "yyy"}
    cache = migration(old, new, budget=5)
    assert old == {} and new == {"y": "yyy"} and cache.weight == 3


def test_an_entry_above_the_budget_is_not_kept():
    old, new = old_places(a="one"), {}
    cache = migration(old, new, budget=5)
    cache.set("a", "too long")
    assert new == {} and old == {} and cache.get("a") is None
    grown = migration(old_places(a="one"), {}, budget=5, convert=lambda key, entry: entry * 3)
    assert grown.get("a") == "oneoneone" and grown.weight == 0


def test_a_budget_in_entries():
    cache = migration(old_places(a="1", b="2", c="3"), {}, budget=2, weigh=lambda entry: 1)
    assert cache.weight == 2 and cache.get("a") is None and cache.get("c") == "3"


def test_it_ends_on_its_date():
    now = [10.0]
    old, new = old_places(a="one", b="two"), {}
    cache = migration(old, new, until=20, clock=lambda: now[0])
    assert cache.get("a") == "ONE" and cache.active
    now[0] = 20
    assert cache.get("b") is None and not cache.active
    assert old == {} and new == {"a": "ONE"} and cache.weight == 3


def test_it_ends_when_no_hits_are_left():
    old = old_places(a="one", b="two", c="other")
    cache = migration(old, quiet_after=3)
    for key in ("x", "c", "a", "x", "y"):  # the hit starts the count again
        cache.get(key)
    assert cache.active
    cache.get("z")
    assert not cache.active and old == {} and cache.get("b") is None
    assert cache.weight == 3


def test_it_ends_when_the_old_place_is_empty():
    asked = []

    def old_key(key):
        asked.append(key)
        return f"v1:{key}"

    cache = migration(old_places(a="one"), old_key=old_key)
    assert cache.get("a") == "ONE" and not cache.active
    cache.get("b")
    cache.set("c", "3")
    assert asked == ["a"]


@pytest.mark.parametrize("action", ["set", "delete"])
def test_a_change_during_the_conversion_wins(action):
    new = {}

    def slow(key, entry):
        if action == "set":
            cache.set(key, "NEWER")
        else:
            cache.delete(key)
        return convert(key, entry)

    cache = migration(old_places(a="one", b="two"), new, convert=slow)
    assert cache.get("a") == ("NEWER" if action == "set" else "ONE")
    assert new == ({"a": "NEWER"} if action == "set" else {})


def test_threads_never_exceed_the_budget_or_see_a_wrong_entry():
    keys = [str(number) for number in range(60)]
    old, new = old_places(**{key: f"entry {key}" for key in keys}), {}
    cache = migration(old, new, budget=300, quiet_after=10**6)
    problems, start = [], threading.Barrier(6)

    def work(seed):
        pick = random.Random(seed)
        start.wait(5)
        try:
            for _ in range(800):
                key = pick.choice(keys)
                entry = cache.get(key)
                if entry is None:
                    cache.set(key, f"ENTRY {key}")
                elif entry != f"ENTRY {key}":
                    problems.append((key, entry))
                if cache.weight > 300:
                    problems.append(cache.weight)
        except Exception as error:
            problems.append(error)

    threads = [threading.Thread(target=work, args=(seed,)) for seed in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert problems == [] and not any(thread.is_alive() for thread in threads)
    assert cache.weight == sum(map(len, new.values())) + sum(map(len, old.values()))
    assert old.writes == 0


def test_random_steps_agree_with_the_empty_start():
    pick = random.Random(12)
    for _ in range(40):
        values = {str(n): "v" * pick.randint(1, 9) + str(n) for n in range(12)}
        old = old_places(
            **{
                k: pick.choice([v, v, "bad", "other"])
                for k, v in values.items()
                if pick.random() < 0.7
            }
        )
        budget, new = pick.randint(5, 60), {}
        cache, usual = migration(old, new, budget=budget, quiet_after=15), EmptyStart(budget)
        for _ in range(120):
            key = pick.choice(list(values))
            if pick.random() < 0.1:
                values[key] = "w" * pick.randint(1, 9) + key
                cache.set(key, values[key].upper())
                usual.set(key, values[key].upper())
            for tried in (cache, usual):
                entry = tried.get(key)
                if entry is None:
                    tried.set(key, values[key].upper())
                else:
                    assert entry == values[key].upper()
                assert tried.weight <= budget
            assert cache.weight == sum(map(len, [*new.values(), *old.values()]))
        assert old.writes == 0


@pytest.mark.parametrize("options", [{"budget": 0}, {"quiet_after": 0}])
def test_wrong_options_are_refused(options):
    with pytest.raises(ValueError, match="at least 1"):
        migration({}, **options)


def test_one_mapping_for_both_places_is_refused():
    shared = {}
    with pytest.raises(ValueError, match="two mappings"):
        migration(shared, shared)
