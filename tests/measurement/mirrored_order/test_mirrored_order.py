import random

import pytest

from velopt.measurement.mirrored_order import Comparison, baseline, compare, mirrored
from velopt.measurement.mirrored_order.benchmark import Machine


def test_the_order_goes_forward_and_back():
    assert mirrored(["A", "B"], 1) == ["A", "B", "B", "A"]
    assert mirrored(["A", "B", "C"], 2) == ["A", "B", "C", "C", "B", "A"] * 2


def test_every_variant_stands_at_the_same_mean_position():
    for count in (2, 3, 7):
        order = mirrored([str(n) for n in range(count)], 4)
        sums = {name: sum(i for i, n in enumerate(order) if n == name) for name in set(order)}
        assert len(set(sums.values())) == 1


@pytest.mark.parametrize("drift", [0.001, 0.02, 0.5])
def test_a_linear_drift_cancels_where_blocks_invent_a_difference(drift):
    machine = Machine(drift)
    blocks = baseline.compare({"A": machine.runs(1.0), "B": machine.runs(1.0)}, rounds=6)
    machine = Machine(drift)
    result = compare({"A": machine.runs(1.0), "B": machine.runs(1.0)}, rounds=6)
    assert abs(result.ratio("B") - 1) < abs(blocks["B"] - 1) / 5
    assert not result.consistent("B")


def test_the_means_of_equal_variants_are_equal_under_drift():
    machine = Machine(0.3)
    result = compare({"A": machine.runs(5.0), "B": machine.runs(5.0)}, rounds=8)
    assert sum(result.samples["A"]) == pytest.approx(sum(result.samples["B"]))


def test_a_real_difference_is_found_and_consistent():
    machine = Machine(0.001)
    result = compare({"A": machine.runs(1.0), "B": machine.runs(0.8)}, rounds=5)
    assert result.ratio("B") == pytest.approx(0.8, abs=0.01)
    assert result.consistent("B")
    assert result.reference == "A" and result.ratio("A") == 1


def test_one_disturbed_pair_does_not_move_the_ratio():
    pick, calls = random.Random(4), []

    def run(cost):
        def one():
            calls.append(cost)
            return cost * (40 if len(calls) == 9 else pick.uniform(0.999, 1.001))

        return one

    result = compare({"A": run(1.0), "B": run(2.0)}, rounds=6)
    assert result.ratio("B") == pytest.approx(2.0, rel=0.01)


def test_the_runs_happen_in_the_promised_order_after_the_warm_up():
    seen = []
    variants = {name: (lambda n=name: seen.append(n) or 1.0) for name in "AB"}
    compare(variants, rounds=2, warmup=2)
    assert seen == ["A", "A", "B", "B", *"ABBAABBA"]
    seen.clear()
    compare(variants, rounds=1, warmup=0)
    assert seen == list("ABBA")


def test_medians_are_per_variant():
    comparison = Comparison("A", {"A": (1.0, 2.0, 9.0), "B": (2.0, 4.0, 9.0)})
    assert comparison.median("A") == 2.0
    assert comparison.ratios("B") == [2.0, 2.0, 1.0]
    assert not comparison.consistent("B")


def test_wrong_arguments_are_refused():
    with pytest.raises(ValueError, match="rounds"):
        mirrored(["A", "B"], 0)
    with pytest.raises(ValueError, match="two variants"):
        compare({"A": lambda: 1.0})


def test_an_exception_of_a_variant_reaches_the_caller():
    with pytest.raises(KeyError):
        compare({"A": lambda: 1.0, "B": lambda: {}["missing"]})
