import math
import random

import pytest

from velopt.measurement.speed_covariate import (
    SpeedRun,
    adjust_for_speed,
    baseline,
    student_quantile,
)


def simulate(truth, drift, seed, pairs=8, noise=0.01, b=-1.0, blocks=False, reading_noise=0.0):
    pick = random.Random(f"{truth}/{drift}/{seed}/{noise}")
    runs = []
    for pair in range(pairs):
        level = math.exp(pick.gauss(0, 0.2)) if blocks else 1.0
        for name in ("old", "new") if pair % 2 == 0 else ("new", "old"):
            speed = math.exp(pick.gauss(0, 0.05)) * (1 - drift * (name == "new"))
            cost = level * (truth if name == "new" else 1.0) * speed**b
            cost *= math.exp(pick.gauss(0, noise))
            read = speed * math.exp(pick.gauss(0, reading_noise))
            runs.append(SpeedRun(name, cost, read, pair if blocks else None))
    return runs


def judge(runs, **options):
    return adjust_for_speed(runs, reference="old", candidate="new", **options)


def plain_least_squares(runs):
    """log m = a + b log s + e x, by solving the normal equations with all columns."""
    blocks = sorted({r.block for r in runs}, key=repr)
    rows = [
        [float(r.variant == "new"), math.log(r.speed), *(float(r.block == k) for k in blocks)]
        for r in runs
    ]
    y = [math.log(r.measure) for r in runs]
    size = len(rows[0])
    table = [
        [sum(row[i] * row[j] for row in rows) for j in range(size)]
        + [sum(row[i] * value for row, value in zip(rows, y, strict=True))]
        for i in range(size)
    ]
    for i in range(size):
        for k in range(size):
            if k != i:
                factor = table[k][i] / table[i][i]
                table[k] = [a - factor * c for a, c in zip(table[k], table[i], strict=True)]
    return [table[i][size] / table[i][i] for i in range(size)]


@pytest.mark.parametrize("blocks", [False, True])
def test_the_fit_equals_plain_least_squares(blocks):
    for seed in range(20):
        runs = simulate(0.9, 0.1, seed, noise=0.05, blocks=blocks)
        found = judge(runs, permutations=100)
        effect, exponent, *_ = plain_least_squares(runs)
        assert math.log(found.ratio) == pytest.approx(effect)
        assert found.exponent == pytest.approx(exponent)


@pytest.mark.parametrize(
    ("confidence", "freedom", "expected"),
    [(0.95, 1, 12.706), (0.95, 2, 4.303), (0.95, 5, 2.571), (0.95, 30, 2.042), (0.99, 7, 3.499)],
)
def test_student_quantiles_match_the_table(confidence, freedom, expected):
    assert student_quantile(confidence, freedom) == pytest.approx(expected, abs=1e-3)


@pytest.mark.parametrize("blocks", [False, True])
def test_the_interval_holds_the_truth_about_as_often_as_promised(blocks):
    found = [
        judge(simulate(0.9, 0.08, seed, blocks=blocks), permutations=100) for seed in range(300)
    ]
    inside = sum(f.low <= 0.9 <= f.high for f in found)
    assert 0.90 * len(found) <= inside <= 0.99 * len(found)


def test_no_difference_is_rarely_claimed_although_speed_drifts():
    found = [judge(simulate(1.0, 0.1, seed), permutations=200) for seed in range(300)]
    assert sum(f.verdict != "undecided" for f in found) <= 0.09 * len(found)
    assert sum(f.p <= 0.05 for f in found) <= 0.10 * len(found)
    # The comparison as measured would have claimed a slowdown every time.
    assert all(f.raw > 1.03 for f in found)


def test_it_is_unbiased_when_speed_drifts_against_one_variant():
    found = [judge(simulate(1.0, 0.1, seed), permutations=100) for seed in range(200)]
    mean = math.exp(sum(math.log(f.ratio) for f in found) / len(found))
    assert mean == pytest.approx(1.0, abs=0.005)
    assert sum(any("speed differs" in w for w in f.warnings) for f in found) > 180


def test_noisy_speed_readings_leave_part_of_the_drift_in_the_result():
    """The limit of the method: an error in the covariate weakens the correction."""
    found = [
        judge(simulate(1.0, 0.1, seed, reading_noise=0.05), permutations=100) for seed in range(100)
    ]
    mean = math.exp(sum(math.log(f.ratio) for f in found) / len(found))
    assert mean > 1.03
    assert sum(f.verdict == "higher" for f in found) > 25


def test_a_real_difference_is_found_and_the_raw_one_stays_visible():
    found = judge(simulate(1.15, 0.1, 3))
    assert found.verdict == "higher"
    assert found.low < 1.15 < found.high
    assert found.raw > 1.22
    assert found.p < 0.01
    assert found.exponent == pytest.approx(-1, abs=0.2)
    assert found.explained > 0.8
    assert found.speed_ratio < 0.93


def test_a_variant_that_slows_the_machine_itself_is_warned_about():
    # The candidate's own load lowers the clock: its higher cost is real, and is removed.
    found = judge(simulate(1.0, 0.2, 1))
    assert found.verdict != "higher"  # the slowdown that the variant causes is gone
    assert found.raw > 1.15
    assert found.ratio == pytest.approx(1.0, abs=0.05)
    assert any("causes" in w for w in found.warnings)
    assert any("overlap" in w for w in found.warnings)


def test_a_speed_that_never_varies_gives_the_raw_result():
    runs = [SpeedRun("old", 10 + i % 3, 2.0) for i in range(8)]
    runs += [SpeedRun("new", 12 + i % 3, 2.0) for i in range(8)]
    found = judge(runs)
    assert found.ratio == pytest.approx(found.raw)
    assert found.exponent is None and found.explained == 0.0 and not found.warnings
    assert found.verdict == "higher"


def test_identical_figures_give_no_difference():
    runs = [SpeedRun(name, 7.0, 1.0) for name in ("old", "new") for _ in range(4)]
    found = judge(runs)
    assert (found.ratio, found.low, found.high, found.p) == (1.0, 1.0, 1.0, 1.0)
    assert found.verdict == "undecided"


def test_speed_that_is_the_variant_in_disguise_is_undecided():
    runs = [SpeedRun("old", 10.0 + i / 10, 2.0) for i in range(5)]
    runs += [SpeedRun("new", 12.0 + i / 10, 1.5) for i in range(5)]
    found = judge(runs)
    assert found.verdict == "undecided" and found.ratio is None
    assert "told apart" in found.reason and found.raw > 1.1


def test_blocks_that_never_hold_both_variants_are_undecided():
    runs = [SpeedRun("old", 1.0, 1.0, 1)] * 3 + [SpeedRun("new", 1.0, 1.0, 2)] * 3
    assert judge(runs).reason == "no block holds runs of both variants"


def test_too_many_blocks_for_the_runs_are_undecided():
    found = judge(simulate(1.0, 0.0, 1, pairs=3, blocks=True))
    assert found.verdict == "undecided" and "too few" in found.reason


def test_few_labellings_are_all_tried_and_many_are_sampled_the_same_each_time():
    small = simulate(1.3, 0.0, 2, pairs=3, noise=0.001)
    assert judge(small).p * 20 == pytest.approx(round(judge(small).p * 20))  # of 20 labellings
    large = simulate(1.01, 0.05, 2)
    assert judge(large, seed=5) == judge(large, seed=5)


@pytest.mark.parametrize(
    "runs",
    [
        [SpeedRun("old", 1, 1)] * 2 + [SpeedRun("new", 1, 1)] * 5,
        [SpeedRun("old", 1, 1)] * 3 + [SpeedRun("new", 1, 1)] * 3 + [SpeedRun("x", 1, 1)],
        [SpeedRun("old", 1, 0.0)] * 3 + [SpeedRun("new", 1, 1)] * 3,
        [SpeedRun("old", math.nan, 1)] * 3 + [SpeedRun("new", 1, 1)] * 3,
        [SpeedRun("old", 1, 1, 1)] * 3 + [SpeedRun("new", 1, 1)] * 3,
    ],
)
def test_wrong_runs_are_refused(runs):
    with pytest.raises(ValueError):
        judge(runs)


def test_the_baseline_has_nothing_left_when_one_variant_drifted():
    runs = simulate(1.0, 0.25, 1)
    arms = [[(r.measure, r.speed) for r in runs if r.variant == n] for n in ("old", "new")]
    assert baseline.ratio_without_drifted(*arms) is None
