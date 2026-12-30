import asyncio
import math
import random
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.concurrency.cost_estimate import CostModel
from velopt.concurrency.cost_estimate.baseline import SizeModel
from velopt.concurrency.two_lanes import TooHeavy, TwoLanes


def test_cost_is_the_weighted_sum_and_the_threshold_decides():
    model = CostModel({"pixels": 2.0, "pages": 100.0}, base=5, threshold=1000)
    estimate = model.estimate({"pixels": 300, "pages": 3})
    assert estimate.cost == 2 * 300 + 100 * 3 + 5
    assert not estimate.heavy
    assert model.estimate({"pixels": 300, "pages": 4}).heavy
    assert not CostModel({"x": 1}, threshold=7).estimate({"x": 7}).heavy  # exactly at the limit
    assert model.estimate({}).cost == 5


def test_more_of_a_driver_never_looks_cheaper_whatever_was_learned():
    pick = random.Random(1)
    model = CostModel({"a": 0.5, "b": 3, "c": 0}, threshold=50, base=1)
    for _ in range(300):
        drivers = {name: pick.uniform(0, 100) for name in "abc"}
        more = {name: amount + pick.choice([0, 1, 50]) for name, amount in drivers.items()}
        low, high = model.estimate(drivers), model.estimate(more)
        assert low.cost <= high.cost
        assert low.heavy <= high.heavy
        model.learn(low, low.cost * pick.uniform(0, 5))


def test_the_correction_follows_the_outcomes_and_makes_later_guesses_right():
    model = CostModel({"rows": 1.0}, threshold=250, rate=0.2)
    assert not model.estimate({"rows": 100}).heavy
    for _ in range(60):
        model.learn(model.estimate({"rows": 100}), actual=300)
    assert model.correction == pytest.approx(3, rel=0.01)
    assert model.estimate({"rows": 100}).heavy


def test_the_correction_is_bounded_however_long_and_wild_the_outcomes_are():
    pick, model = random.Random(2), CostModel({"x": 1}, threshold=10, rate=0.5, max_correction=3)
    for _ in range(500):
        actual = pick.choice([0, 1e-300, 1, 1e300])
        model.learn(model.estimate({"x": 7}), actual)
        assert 1 / 3 - 1e-9 <= model.correction <= 3 + 1e-9
    fresh = CostModel({"x": 1}, threshold=10, rate=0.1, max_correction=4)
    fresh.learn(fresh.estimate({"x": 1}), actual=1e12)
    assert fresh.correction == pytest.approx(4**0.1)  # one odd job moves it by a tenth at most


def test_twice_and_half_cancel_each_other_nearly():
    model = CostModel({"x": 1}, threshold=10, rate=0.01)
    for _ in range(200):
        model.learn(model.estimate({"x": 5}), 10)
        model.learn(model.estimate({"x": 5}), 2.5)
    assert model.correction == pytest.approx(1, abs=0.02)


def test_an_outcome_is_compared_with_the_guess_before_correction():
    model = CostModel({"x": 1}, threshold=10, rate=1)
    old = model.estimate({"x": 10})
    model.learn(old, 20)
    assert model.correction == pytest.approx(2)
    model.learn(model.estimate({"x": 10}), 20)  # a guess that was right changes nothing
    model.learn(old, 20)  # neither does an old one with the same outcome
    assert model.correction == pytest.approx(2)


def test_no_guess_and_no_learning_leave_the_model_alone():
    model = CostModel({"x": 1}, threshold=10)
    model.learn(model.estimate({}), 1000)
    assert model.correction == 1
    fixed = CostModel({"x": 1}, threshold=10, rate=0)
    fixed.learn(fixed.estimate({"x": 1}), 1000)
    assert fixed.correction == 1


def test_an_estimate_explains_itself():
    model = CostModel({"cells": 0.5, "sheets": 10}, base=1, threshold=50)
    line = model.estimate({"sheets": 2, "cells": 200}).explain()
    assert line == "heavy: 121 against 50 = (cells 100 + sheets 20 + base 1) x 1"
    assert model.estimate({}).explain().startswith("light: 1 against 50")


def test_a_wrong_guess_changes_the_lane_and_never_the_result():
    async def main(model):
        lanes = TwoLanes(2, 1)

        async def job(size):
            async def work(lane):
                if lane == "light" and size > 50:
                    raise TooHeavy
                return size * 2

            return await lanes.run(work, heavy=model.estimate({"bytes": 100 - size}).heavy)

        return await asyncio.gather(*(job(size) for size in range(100)))

    models = [
        SizeModel(50),
        CostModel({"bytes": 1}, threshold=0),
        CostModel({"bytes": 0}, threshold=9),
    ]
    for model in models:  # guesses upside down, all heavy, all light
        assert asyncio.run(main(model)) == [size * 2 for size in range(100)]


def test_learning_from_many_threads_loses_no_outcome():
    model = CostModel({"x": 1}, threshold=1, rate=0.001)
    estimate = model.estimate({"x": 1})
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: model.learn(estimate, 2), range(2000)))
    assert math.log(model.correction, 2) == pytest.approx(1 - 0.999**2000)


@pytest.mark.parametrize(
    "arguments",
    [
        ({}, {"threshold": 1}),
        ({"x": -1}, {"threshold": 1}),
        ({"x": math.nan}, {"threshold": 1}),
        ({"x": 1}, {"threshold": math.inf}),
        ({"x": 1}, {"threshold": 1, "base": -1}),
        ({"x": 1}, {"threshold": 1, "rate": 2}),
        ({"x": 1}, {"threshold": 1, "max_correction": 0.5}),
    ],
)
def test_a_wrong_model_is_refused(arguments):
    weights, options = arguments
    with pytest.raises(ValueError, match=r"must be|needed"):
        CostModel(weights, **options)


def test_wrong_drivers_and_outcomes_are_refused():
    model = CostModel({"x": 1}, threshold=1)
    with pytest.raises(ValueError, match="no weight for y"):
        model.estimate({"x": 1, "y": 2})
    for wrong in (-1, math.nan, math.inf):
        with pytest.raises(ValueError, match="x must be"):
            model.estimate({"x": wrong})
        with pytest.raises(ValueError, match="actual must be"):
            model.learn(model.estimate({"x": 1}), wrong)
