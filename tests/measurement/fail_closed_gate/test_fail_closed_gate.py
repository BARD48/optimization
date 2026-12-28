import math
import random

import pytest

from velopt.measurement.fail_closed_gate import MetricLimit, decide
from velopt.measurement.fail_closed_gate.baseline import exit_code
from velopt.measurement.fail_closed_gate.benchmark import SUITE

COST, QUALITY = MetricLimit(most=1.05), MetricLimit(least=0.95)
LIMITS = {"cost": COST, "quality": QUALITY}
REFERENCE = {"cost": [10.0, 20.0, 30.0, 40.0, 50.0], "quality": [0.9] * 5}


def scaled(cost=1.0, quality=1.0):
    return {
        "cost": [value * cost for value in REFERENCE["cost"]],
        "quality": [value * quality for value in REFERENCE["quality"]],
    }


@pytest.mark.parametrize(
    ("change", "verdict", "code"),
    [
        ({}, "pass", 0),
        ({"cost": 0.5, "quality": 1.1}, "pass", 0),
        ({"cost": 1.04}, "pass", 0),
        ({"cost": 1.06}, "fail", 1),
        ({"quality": 0.96}, "pass", 0),
        ({"quality": 0.94}, "fail", 1),
    ],
)
def test_complete_comparisons(change, verdict, code):
    decision = decide(REFERENCE, scaled(**change), LIMITS)
    assert (decision.verdict, decision.exit_code) == (verdict, code)
    assert decision.ratios["cost"] == pytest.approx(change.get("cost", 1))
    assert exit_code(REFERENCE, scaled(**change), LIMITS) == code


def test_the_limit_itself_is_allowed():
    decision = decide({"cost": [4.0] * 5}, {"cost": [5.0] * 5}, {"cost": MetricLimit(most=1.25)})
    assert decision.verdict == "pass"


@pytest.mark.parametrize(
    ("candidate", "reason"),
    [
        (None, "no figures of the candidate"),
        ({}, "no figures of the candidate"),
        ({"quality": [0.9] * 5}, "cost: missing in the candidate"),
        ({"cost": [], "quality": []}, "5 reference values and 0"),
        (scaled() | {"cost": [10.0] * 4}, "5 reference values and 4"),
        (scaled() | {"cost": [10.0, 20.0, None, 40.0, 50.0]}, "1 of 5 pairs are incomplete"),
        (scaled() | {"cost": [math.nan] * 5}, "5 of 5 pairs are incomplete"),
        (scaled() | {"cost": [10.0, 20.0, 30.0, 40.0, math.inf]}, "1 of 5 pairs"),
        (scaled() | {"cost": [-1.0] * 5}, "5 of 5 pairs"),
    ],
)
def test_an_incomplete_candidate_is_undecided(candidate, reason):
    decision = decide(REFERENCE, candidate, LIMITS)
    assert decision.verdict == "undecided" and decision.exit_code == 3
    assert any(reason in line for line in decision.reasons)


def test_the_reference_can_be_incomplete_as_well():
    assert "reference" in decide(None, scaled(), LIMITS).reasons[0]
    assert decide({"cost": REFERENCE["cost"]}, scaled(), LIMITS).verdict == "undecided"
    nothing = decide(None, None, {})
    assert nothing.verdict == "undecided" and len(nothing.reasons) == 3


def test_too_few_pairs_are_undecided():
    two = {"cost": [1.0, 1.0]}
    assert decide(two, two, {"cost": COST}).reasons == ("cost: 2 pairs, 5 are needed",)
    assert decide(two, two, {"cost": COST}, min_pairs=2).verdict == "pass"
    assert decide({"cost": []}, {"cost": []}, {"cost": COST}, min_pairs=1).verdict == "undecided"


def test_without_limits_nothing_passes():
    assert decide(REFERENCE, scaled(), {}).verdict == "undecided"


def test_something_worse_fails_also_beside_a_gap():
    decision = decide(REFERENCE, {"cost": scaled(cost=2)["cost"]}, LIMITS)
    assert decision.verdict == "fail"
    assert [line.partition(":")[0] for line in decision.reasons] == ["cost", "quality"]


def test_metrics_without_a_limit_are_ignored():
    assert decide({**REFERENCE, "extra": [1]}, scaled(), LIMITS).verdict == "pass"


def test_zeros():
    none, some = {"cost": [0.0] * 5}, {"cost": [0.1] * 5}
    assert decide(none, none, {"cost": COST}).verdict == "pass"
    assert decide(none, some, {"cost": COST}).verdict == "fail"
    assert decide(some, none, {"cost": COST}).verdict == "pass"
    assert decide(some, none, {"cost": QUALITY}).verdict == "fail"


def test_a_spoiled_comparison_never_passes():
    pick = random.Random(8)
    for _ in range(500):
        reference, candidate = scaled(), scaled(cost=pick.uniform(0.2, 1.0))
        side = pick.choice((reference, candidate))
        name = pick.choice(list(side))
        if pick.random() < 0.3:
            del side[name]
        elif pick.random() < 0.5:
            side[name] = side[name][: pick.randrange(5)]
        else:
            side[name] = list(side[name])
            side[name][pick.randrange(5)] = pick.choice((None, math.nan, math.inf, -math.inf, -1))
        assert decide(reference, candidate, LIMITS).exit_code != 0


@pytest.mark.parametrize("ratios", [{}, {"most": 0}, {"least": -1}, {"most": math.nan}])
def test_a_limit_without_a_ratio_is_refused(ratios):
    with pytest.raises(ValueError, match="limit"):
        MetricLimit(**ratios)


def test_min_pairs_must_be_positive():
    with pytest.raises(ValueError, match="min_pairs"):
        decide(REFERENCE, scaled(), LIMITS, min_pairs=0)


def test_the_benchmark_counts_unproven_passes():
    cases = SUITE.datasets["small"]()
    usual, closed = (variant.run(cases) for variant in SUITE.variants)
    assert SUITE.equivalent(usual, closed)
    assert usual.passed_without_proof > 0 and closed.passed_without_proof == 0
