import random
import threading

import pytest

from velopt.concurrency.cost_weighted_limit import WeightedAllowance, baseline

COSTS = {"read": 1, "export": 10}


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


def make(**options):
    clock = Clock()
    options = {"capacity": 30, "period": 60, **options}
    return clock, WeightedAllowance(COSTS, clock=clock, **options)


def test_only_the_dearest_class_is_counted_like_requests():
    clock, weighted = make()
    usual = baseline.RequestCounter(3, 60, clock=clock)
    pick = random.Random(2)
    for _ in range(200):
        clock.now += pick.expovariate(0.1)
        assert weighted.charge("a", "export").allowed == usual.charge("a", "export").allowed


def test_the_sum_is_bounded_whatever_the_mix():
    clock, weighted = make(reserved={"read": 10})
    pick, taken, start = random.Random(4), 0.0, clock.now
    for _ in range(2000):
        clock.now += pick.random()
        charge = weighted.charge("a", pick.choice(["read", "export", "other"]))
        if charge.allowed:
            taken += charge.units
        assert taken <= 30 + (clock.now - start) * 30 / 60 + 1e-6


def test_a_reserve_cannot_be_spent_by_others():
    _, weighted = make(reserved={"read": 10})
    assert [weighted.charge("a", "export").allowed for _ in range(3)] == [True, True, False]
    assert sum(weighted.charge("a", "read").allowed for _ in range(20)) == 10


def test_an_unknown_class_pays_the_highest_price_and_has_no_reserve():
    _, weighted = make(reserved={"read": 10})
    assert weighted.cost_of("mystery") == 10
    weighted.charge("a", "export")
    weighted.charge("a", "export")
    assert not weighted.charge("a", "mystery").allowed


def test_a_refusal_costs_nothing_and_the_wait_hint_is_exact():
    clock, weighted = make(reserved={"export": 5}, capacity=25)
    assert weighted.charge("a", "export").allowed
    assert weighted.charge("a", "export").allowed
    pick = random.Random(6)
    for _ in range(100):
        kind = pick.choice(["read", "export"])
        charge = weighted.charge("a", kind)
        if not charge.allowed:
            clock.now += charge.retry_after * 0.999 - 1e-6
            assert not weighted.charge("a", kind).allowed
            clock.now += charge.retry_after * 0.001 + 2e-6
            assert weighted.charge("a", kind).allowed


def test_clients_are_apart_and_only_a_bounded_number_is_remembered():
    _, weighted = make(max_clients=2)
    for _ in range(3):
        weighted.charge("a", "export")
    assert weighted.charge("b", "export").allowed
    assert not weighted.charge("a", "export").allowed
    weighted.charge("c", "read")  # forgets b
    weighted.charge("d", "read")  # forgets a
    assert weighted.charge("a", "export").allowed


@pytest.mark.parametrize(
    ("costs", "options"),
    [
        ({}, {}),
        ({"a": 0}, {}),
        (COSTS, {"capacity": 0}),
        (COSTS, {"period": float("inf")}),
        (COSTS, {"reserved": {"nope": 1}}),
        (COSTS, {"reserved": {"read": -1}}),
        (COSTS, {"reserved": {"read": 25}}),
        (COSTS, {"max_clients": 0}),
    ],
)
def test_wrong_setup(costs, options):
    with pytest.raises(ValueError):
        WeightedAllowance(costs, **{"capacity": 30, "period": 60, **options})


def test_concurrent_callers_cannot_overspend():
    _, weighted = make()
    allowed = []

    def ask():
        allowed.extend(weighted.charge("a", "read").allowed for _ in range(50))

    threads = [threading.Thread(target=ask) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert sum(allowed) == 30
