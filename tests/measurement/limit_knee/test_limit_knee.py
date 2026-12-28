import math
import random

import pytest

from velopt.measurement.limit_knee import LimitSample, find_knee
from velopt.measurement.limit_knee.baseline import smallest_that_survived
from velopt.measurement.limit_knee.benchmark import SUITE


def run(costs, kind="refaults", operations=100):
    """Samples from {limit: cost per operation}."""
    return [
        LimitSample(limit, operations, **{kind: cost * operations}) for limit, cost in costs.items()
    ]


@pytest.mark.parametrize(
    ("kind", "unit"), [("refaults", 1.0), ("stalled", 0.0005), ("swapped", 4096.0)]
)
def test_each_cost_shows_the_knee(kind, unit):
    samples = run({1: 90 * unit, 2: 40 * unit, 3: 5 * unit, 4: 0.5 * unit, 5: 0, 6: 0}, kind)
    knee = find_knee(samples)
    assert (knee.limit, knee.too_small, knee.reason) == (4, 3, "")
    assert [cost.limit for cost in knee.costs] == [1, 2, 3, 4, 5, 6]
    assert getattr(knee.costs[0], kind) == pytest.approx(90 * unit)


def test_seeded_knees_are_found_through_noise():
    pick = random.Random(5)
    for _ in range(100):
        true = pick.randrange(2, 9)
        samples = [
            LimitSample(limit, 1000, refaults=1000 * max(0.0, cost + pick.uniform(0, 0.4)))
            for limit in range(1, 12)
            for cost in [max(0, true - limit) * pick.uniform(5, 30)]
            for _ in range(3)
        ]
        pick.shuffle(samples)
        knee = find_knee(samples)
        assert (knee.limit, knee.too_small) == (true, true - 1)


def test_a_level_that_no_limit_removes_does_not_matter():
    assert find_knee(run({1: 80, 2: 30.8, 3: 30.2, 4: 30.5, 5: 30})).limit == 2


def test_a_lucky_run_below_the_knee_is_not_the_knee():
    assert find_knee(run({1: 90, 2: 0, 3: 60, 4: 0, 5: 0})).limit == 4


def test_an_unlucky_run_is_outvoted():
    samples = run({1: 90, 2: 50, 3: 0, 4: 0, 5: 0}) * 2 + run({4: 70})
    assert find_knee(samples).limit == 3


def test_killed_runs_cost_infinitely_much():
    samples = [LimitSample(1, 0), *run({2: 0, 3: 0, 4: 0})]
    knee = find_knee(samples)
    assert knee.limit == 2 == smallest_that_survived(samples)
    assert math.isinf(knee.costs[0].refaults)
    none = find_knee([LimitSample(limit, 0) for limit in range(1, 6)])
    assert none.limit is None and "nothing got done" in none.reason


def test_too_few_limits_give_no_answer():
    samples = run({1: 90, 2: 0, 3: 0}) * 10
    knee = find_knee(samples)
    assert knee.limit is None and "3 limits, 4 are needed" in knee.reason
    assert find_knee(samples, min_limits=3).limit == 2
    assert find_knee([]).limit is None


def test_costs_that_still_fall_give_no_answer():
    knee = find_knee(run({1: 90, 2: 60, 3: 40, 4: 20}))
    assert knee.limit is None and knee.too_small == 3 and "larger" in knee.reason


@pytest.mark.parametrize("level", [0, 500])
def test_when_all_limits_are_alike_the_knee_is_elsewhere(level):
    knee = find_knee(run(dict.fromkeys(range(1, 8), level)))
    assert knee.limit is None and "all limits cost the same" in knee.reason


def test_the_accepted_costs_can_be_chosen():
    samples = run({1: 90, 2: 8, 3: 0, 4: 0, 5: 0})
    assert find_knee(samples).limit == 3 and find_knee(samples, refaults=10).limit == 2


@pytest.mark.parametrize(
    "sample",
    [
        LimitSample(0, 1),
        LimitSample(1, -1),
        LimitSample(1, 1, refaults=-1),
        LimitSample(1, 1, stalled=math.nan),
        LimitSample(1, 1, swapped=math.inf),
    ],
)
def test_impossible_samples_are_refused(sample):
    with pytest.raises(ValueError, match="not a possible sample"):
        find_knee([sample])


@pytest.mark.parametrize("options", [{"min_limits": 2}, {"refaults": -1}, {"stalled": -1}])
def test_impossible_options_are_refused(options):
    with pytest.raises(ValueError, match="min_limits"):
        find_knee([], **options)


def test_nothing_killed_is_not_enough():
    samples = run({1: 90, 2: 50, 3: 0, 4: 0, 5: 0})
    assert smallest_that_survived(samples) == 1 and smallest_that_survived([]) is None
    programs = SUITE.datasets["small"]()
    survived, knee = (variant.run(programs) for variant in SUITE.variants)
    assert SUITE.equivalent(survived, knee)
    assert survived.too_small > 0 and knee.too_small == 0
