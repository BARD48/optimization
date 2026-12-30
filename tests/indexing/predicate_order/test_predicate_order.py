import random

import pytest

from velopt.indexing.predicate_order import PredicateChain, baseline, cheapest_first


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class Condition:
    """Takes ``cost`` seconds of a made-up clock and counts its calls."""

    def __init__(self, clock, cost, accept):
        self.clock, self.cost, self.accept, self.calls = clock, cost, accept, 0

    def __call__(self, item):
        self.calls += 1
        self.clock.now += self.cost
        return self.accept(item)


def test_answers_are_those_of_the_plain_filter():
    pick = random.Random(6)
    clock = Clock()
    for _ in range(100):
        limits = [pick.randrange(1, 30) for _ in range(pick.randrange(5))]
        conditions = [
            Condition(clock, pick.random(), lambda item, limit=limit: item % 31 < limit)
            for limit in limits
        ]
        items = [pick.randrange(1000) for _ in range(120)]
        expected = baseline.matching(items, conditions)
        chain = PredicateChain(conditions, sample_every=pick.randint(1, 20), clock=clock)
        assert [item for item in items if chain(item)] == expected
        ordered = cheapest_first(conditions, items[:10], clock=clock)
        assert sorted(map(id, ordered)) == sorted(map(id, conditions))
        assert baseline.matching(items, ordered) == expected


def test_the_expensive_condition_is_asked_seldom():
    clock = Clock()
    expensive = Condition(clock, 100.0, lambda item: item % 2)
    cheap = Condition(clock, 1.0, lambda item: item % 50 == 1)
    chain = PredicateChain([expensive, cheap], sample_every=100, clock=clock)
    assert sum(map(chain, range(10_000))) == 200
    assert chain.order == (1, 0)
    # 16 items to start with, one in a hundred for measuring, and those the cheap one accepts.
    assert expensive.calls <= 16 + 100 + 200


def test_cost_and_rejection_are_weighed_against_each_other():
    clock = Clock()
    slow_but_strict = Condition(clock, 4.0, lambda item: item % 10 == 0)  # 4 / 0.9
    quick_but_lax = Condition(clock, 1.0, lambda item: item % 10 != 0)  # 1 / 0.1
    never_rejects = Condition(clock, 0.001, lambda item: True)
    given = [never_rejects, quick_but_lax, slow_but_strict]
    ordered = cheapest_first(given, range(100), clock=clock)
    assert ordered == [slow_but_strict, quick_but_lax, never_rejects]


def test_equal_conditions_keep_their_order():
    clock = Clock()
    given = [Condition(clock, 1.0, lambda item: item % 2) for _ in range(5)]
    assert cheapest_first(given, range(10), clock=clock) == given
    assert cheapest_first(given, [], clock=clock) == given
    chain = PredicateChain(given, clock=clock)
    list(map(chain, range(1000)))
    assert chain.order == (0, 1, 2, 3, 4)


def test_the_order_follows_the_data():
    clock = Clock()
    first = Condition(clock, 1.0, lambda item: item >= 1000)
    second = Condition(clock, 1.0, lambda item: item < 1000)
    chain = PredicateChain([second, first], sample_every=1, clock=clock)
    list(map(chain, range(1000)))
    assert chain.order == (1, 0)
    list(map(chain, range(1000, 4000)))
    assert chain.order == (0, 1)


def test_answers_need_only_be_true_or_false_in_spirit():
    chain = PredicateChain([lambda item: item, lambda item: [item]])
    assert [chain(value) for value in ("a", "", None, 3) * 10] == [True, False, False, True] * 10


def test_no_conditions_accept_everything():
    assert PredicateChain([])("anything") is True
    assert cheapest_first([], [1]) == []


def test_errors_are_passed_on_and_the_chain_still_works():
    def careful(item):
        if item is None:
            raise TypeError("no item")
        return item > 1

    chain = PredicateChain([careful], sample_every=1)
    for _ in range(3):
        with pytest.raises(TypeError, match="no item"):
            chain(None)
        assert chain(2) and not chain(1)


def test_an_impossible_sampling_rate_is_refused():
    with pytest.raises(ValueError, match="sample_every"):
        PredicateChain([], sample_every=0)
