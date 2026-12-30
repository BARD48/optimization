import random

import pytest

from velopt.measurement.cache_value_bound import break_even, cache_ceiling
from velopt.measurement.cache_value_bound.baseline import CountingCache, measured_hits
from velopt.measurement.cache_value_bound.benchmark import SUITE


def log(pick, count, distinct):
    keys, now, times = [], 0.0, []
    for _ in range(count):
        # Old keys come again soon, or after a long time, or not at all.
        recent = keys and pick.random() < 0.5
        keys.append(pick.choice(keys[-8:]) if recent else pick.randrange(distinct))
        now += pick.choice((0, 0.5, 1, 10))
        times.append(now)
    return keys, times


@pytest.mark.parametrize("lifetime", [None, 0.5, 5, 60, 1000])
def test_the_same_hits_as_real_caches(lifetime):
    pick = random.Random(str(lifetime))
    for _ in range(40):
        keys, times = log(pick, pick.randrange(200), pick.choice((1, 5, 40, 500)))
        sizes = {pick.randrange(1, 60) for _ in range(6)} | {1}
        ceiling = cache_ceiling(keys, sizes=sizes, times=times, lifetime=lifetime)
        assert ceiling.hits == measured_hits(keys, [*sizes, None], times, lifetime)
        assert (ceiling.requests, ceiling.distinct) == (len(keys), len(set(keys)))


def test_without_a_limit_every_repeat_is_a_hit():
    ceiling = cache_ceiling("abcabca")
    assert ceiling.hits == {None: 4} and ceiling.share() == pytest.approx(4 / 7)


def test_the_size_decides_how_far_back_a_repeat_may_be():
    ceiling = cache_ceiling("abcabc", sizes=[1, 2, 3, 99])
    assert ceiling.hits == {1: 0, 2: 0, 3: 3, 99: 3, None: 3}
    assert cache_ceiling("aabbcc", sizes=[1]).share(1) == 0.5


def test_the_scope_is_part_of_the_key():
    requests = [("ann", "q"), ("bob", "q"), ("eve", "q"), ("ann", "q")]
    assert cache_ceiling(question for _, question in requests).share() == 0.75
    assert cache_ceiling(requests).share() == 0.25


def test_an_entry_lives_from_when_it_was_stored():
    times = [0, 6, 12, 18]
    ceiling = cache_ceiling("aaaa", times=times, lifetime=10)
    assert ceiling.hits == {None: 2}  # 6 hits, 12 stores again, 18 hits
    assert cache_ceiling("aa", times=[0, 10], lifetime=10).share() == 0.5


def test_empty_and_single():
    assert cache_ceiling([]).share() is None and cache_ceiling([], sizes=[3]).share(3) is None
    assert cache_ceiling(["a"], sizes=[3]).share(3) == 0
    assert cache_ceiling([None, None]).share() == 0.5


@pytest.mark.parametrize(
    ("options", "reason"),
    [
        ({"sizes": [0]}, "at least one entry"),
        ({"lifetime": 5}, "needs times"),
        ({"lifetime": 0, "times": [1, 2]}, "above 0"),
        ({"times": [2, 1]}, "backwards"),
        ({"times": [1]}, "2 keys and 1 times"),
    ],
)
def test_impossible_arguments_are_refused(options, reason):
    with pytest.raises(ValueError, match=reason):
        cache_ceiling("ab", **options)


def cost(ratio, compute, lookup, check, store):
    return lookup + ratio * check + (1 - ratio) * (compute + store)


def test_the_break_even_point_is_where_the_costs_are_equal():
    pick = random.Random(9)
    never = 0
    for _ in range(500):
        costs = {name: pick.uniform(0, 10) for name in ("compute", "lookup", "check", "store")}
        ratio = break_even(**costs)
        if ratio is None:
            never += 1
            assert all(cost(r / 20, **costs) >= costs["compute"] - 1e-9 for r in range(21))
        else:
            assert cost(ratio, **costs) == pytest.approx(costs["compute"])
            assert cost(min(1, ratio + 0.01), **costs) < costs["compute"]
    assert 0 < never < 500


def test_break_even_at_the_edges():
    assert break_even(compute=10, lookup=0) == 0
    assert break_even(compute=10, lookup=10) is None
    assert break_even(compute=0, lookup=0) is None
    assert break_even(compute=5, lookup=1, check=5) is None
    with pytest.raises(ValueError, match="negative"):
        break_even(compute=1, lookup=-1)


def test_the_real_cache_that_is_compared_with():
    cache = CountingCache(2)
    assert [cache.ask(key) for key in "abacb"] == [False, False, True, False, False]


def test_the_benchmark_variants_agree():
    data = SUITE.datasets["small"]()
    built, bounded = (variant.run(data) for variant in SUITE.variants)
    assert SUITE.equivalent(built, bounded) and bounded.caches_built == 0
