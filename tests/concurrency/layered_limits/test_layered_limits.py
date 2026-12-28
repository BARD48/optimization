import random
import sys
import threading

import pytest

from velopt.concurrency.layered_limits import LimitChain, LimitDecision, LimitLayer, baseline


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def allowed(limits, count, **keys):
    return sum(limits.charge(keys).allowed for _ in range(count))


def test_a_flood_leaves_the_shared_limit_alone():
    layers = [LimitLayer("user", 1, 3), LimitLayer("all", 1, 10)]
    limits = LimitChain(layers, clock=Clock())
    assert allowed(limits, 1000, user="loud") == 3
    assert allowed(limits, 1000, user="a") == 3
    assert allowed(limits, 1000, user="b") == 3
    assert allowed(limits, 1000, user="c") == 1  # ten in all
    usual = baseline.WidestFirst(layers, clock=Clock())
    assert allowed(usual, 1000, user="loud") == 3
    assert allowed(usual, 1000, user="a") == 0


def test_a_call_refused_further_out_costs_the_narrow_layers_nothing():
    clock = Clock()
    limits = LimitChain(
        [LimitLayer("user", 0.001, 5), LimitLayer("team", 0.001, 4), LimitLayer("all", 1, 2)],
        clock=clock,
    )
    keys = {"user": 1, "team": 1}
    assert [limits.charge(keys).allowed for _ in range(100)] == [True, True] + [False] * 98
    clock.now = 2.0
    # the 98 refused calls were not charged to the user and the team, so two more pass
    assert [limits.charge(keys).refused_by for _ in range(4)] == [None, None, "team", "team"]


def test_the_hint_comes_from_the_layer_that_refused_and_is_exact():
    clock = Clock()
    limits = LimitChain([LimitLayer("user", 0.3, 2), LimitLayer("all", 7, 3)], clock=clock)
    assert allowed(limits, 2, user=1) == 2
    refused = limits.charge({"user": 1})
    assert (refused.allowed, refused.refused_by) == (False, "user")
    assert refused.retry_after == pytest.approx(1 / 0.3)
    assert limits.charge({"user": 2}) == LimitDecision(True)
    other = limits.charge({"user": 3})
    assert (other.refused_by, other.retry_after) == ("all", pytest.approx(1 / 7))
    clock.now += refused.retry_after * 0.99
    assert not limits.charge({"user": 1}).allowed
    clock.now = refused.retry_after
    assert limits.charge({"user": 1}).allowed


@pytest.mark.parametrize("seed", range(20))
def test_waiting_as_long_as_the_hint_says_is_always_enough(seed):
    pick, clock = random.Random(seed), Clock()
    limits = LimitChain([LimitLayer("all", pick.uniform(0.01, 90), 1)], clock=clock)
    for _ in range(200):
        clock.now += pick.random()
        decision = limits.charge()
        if not decision.allowed:
            clock.now += decision.retry_after
            assert limits.charge().allowed


def model(layers, calls):
    """Decides the same calls from the history of allowed ones alone, one layer at a time."""
    levels = {}
    for now, keys, cost in calls:
        found = []
        for layer in layers:
            place = layer.name, keys.get(layer.name)
            level, at = levels.get(place, (layer.burst, now))
            found.append((place, min(layer.burst, level + (now - at) * layer.rate)))
        refusing = [n for n, (_, level) in enumerate(found) if level < cost - 1e-9]
        for place, level in found:
            levels[place] = (level if refusing else level - cost), now
        yield layers[refusing[0]].name if refusing else None


@pytest.mark.parametrize("seed", range(10))
def test_random_traffic_agrees_with_the_model(seed):
    pick, clock = random.Random(seed), Clock()
    layers = [
        LimitLayer("user", 2, 4),
        LimitLayer("team", 4, 8),
        LimitLayer("all", 5, 9),
    ]
    now, calls = 0.0, []
    for _ in range(3000):
        now += pick.choice((0, 0, 0.1, 0.5)) * pick.random()
        user = pick.choice((0, 0, 0, 1, 2, 3, 4, None))
        keys = {"team": (user or 0) % 2} if user is None else {"user": user, "team": user % 2}
        calls.append((now, keys, pick.choice((1, 1, 1, 0.5, 3))))
    limits, found = LimitChain(layers, clock=clock), []
    for clock.now, keys, cost in calls:
        found.append(limits.charge(keys, cost=cost).refused_by)
    assert found == list(model(layers, calls))
    assert {None, "user", "team", "all"} == set(found)


def test_the_number_of_buckets_is_bounded_and_active_keys_stay():
    limits = LimitChain(
        [LimitLayer("user", 1, 1), LimitLayer("all", 1, 1e9)], max_keys=10, clock=Clock()
    )
    assert limits.charge({"user": "active"}).allowed
    for number in range(1000):
        assert limits.charge({"user": number}).allowed
        assert not limits.charge({"user": "active"}).allowed
    assert [len(buckets) for buckets in limits._buckets] == [10, 1]


def test_a_refused_call_does_not_even_make_a_wider_bucket():
    limits = LimitChain([LimitLayer("all", 1, 1), LimitLayer("page", 1, 1)], clock=Clock())
    limits.charge({"page": 0})
    for number in range(1, 50):
        limits.charge({"page": number})
    assert len(limits._buckets[1]) == 1


def test_a_clock_that_goes_back_gives_and_takes_nothing():
    clock = Clock()
    limits = LimitChain([LimitLayer("all", 1, 2)], clock=clock)
    clock.now = 100
    assert allowed(limits, 5) == 2
    clock.now = 50
    assert allowed(limits, 5) == 0
    clock.now = 51
    assert allowed(limits, 5) == 1


def test_many_threads_never_pass_more_than_there_is():
    limits = LimitChain([LimitLayer("user", 1, 50), LimitLayer("all", 1, 120)], clock=Clock())
    start, counts = threading.Barrier(8), []

    def work(user):
        start.wait(10)
        counts.append((user, allowed(limits, 500, user=user)))

    before = sys.getswitchinterval()
    sys.setswitchinterval(1e-5)
    try:
        threads = [threading.Thread(target=work, args=(n % 4,)) for n in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
    finally:
        sys.setswitchinterval(before)
    assert len(counts) == 8 and sum(count for _, count in counts) == 120
    paid = 4 * 50 - sum(bucket.level for bucket in limits._buckets[0].values())
    assert paid == pytest.approx(120)  # what was refused by "all" was given back


@pytest.mark.parametrize(
    ("make", "reason"),
    [
        (lambda: LimitChain([]), "at least one layer"),
        (lambda: LimitChain([LimitLayer("a", 1, 1), LimitLayer("a", 2, 2)]), "name of its own"),
        (lambda: LimitChain([LimitLayer("a", 1, 1)], max_keys=0), "max_keys"),
        (lambda: LimitLayer("a", 0, 1), "positive"),
        (lambda: LimitLayer("a", 1, -1), "positive"),
        (lambda: LimitLayer("a", float("nan"), 1), "positive"),
        (lambda: LimitChain([LimitLayer("a", 1, 1)]).charge({"b": 1}), "no such layer"),
        (lambda: LimitChain([LimitLayer("a", 1, 1)]).charge(cost=2), "cost"),
        (lambda: LimitChain([LimitLayer("a", 1, 1)]).charge(cost=0), "cost"),
    ],
)
def test_wrong_arguments(make, reason):
    with pytest.raises(ValueError, match=reason):
        make()
