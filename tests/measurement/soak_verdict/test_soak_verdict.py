import random

import pytest

from velopt.measurement.soak_verdict import assess_growth, baseline
from velopt.measurement.soak_verdict.benchmark import KINDS, series

SEEDS = range(12)


def judge(kind, seed, **options):
    options = {"tolerance_per_hour": 1.0, **options}
    return assess_growth(series(kind, 960, seed), **options)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("clean and flat", "flat"),
        ("clean leak", "growing"),
        ("warm-up, then flat", "flat"),
        ("leak under a saw-tooth", "growing"),
        ("one late step", "step"),
    ],
)
def test_known_runs_are_told_apart(kind, expected, seed):
    assert judge(kind, seed).kind == expected


@pytest.mark.parametrize("seed", SEEDS)
def test_a_saw_tooth_is_never_called_a_leak(seed):
    assert judge("saw-tooth", seed).kind in ("flat", "undecided")
    assert judge("saw-tooth", seed, tolerance_per_hour=4.0).kind == "flat"


def test_the_growth_is_measured():
    verdict = judge("clean leak", 0)
    assert verdict.per_hour == pytest.approx(KINDS["clean leak"].leak, rel=0.02)
    assert verdict.low <= verdict.per_hour <= verdict.high and verdict.step is None
    leak = judge("leak under a saw-tooth", 1)
    assert leak.low <= 5 <= leak.high


def test_the_step_is_measured_and_not_booked_as_growth():
    verdict = judge("one late step", 2)
    assert verdict.step == pytest.approx(40, abs=5)
    assert abs(verdict.per_hour) < 1


def test_a_leak_that_goes_on_beside_a_step_is_a_leak():
    samples = [(t * 60.0, 5 * t / 60 + (100 if t > 200 else 0)) for t in range(480)]
    verdict = assess_growth(samples, tolerance_per_hour=1.0)
    assert verdict.kind == "growing" and verdict.per_hour == pytest.approx(5, rel=0.05)
    assert verdict.step == pytest.approx(100, abs=5)


def test_a_small_step_within_the_tolerance_is_flat():
    samples = [(t * 60.0, 100 + (2 if t > 200 else 0)) for t in range(480)]
    assert assess_growth(samples, tolerance_per_hour=1.0).kind == "flat"


def test_several_steps_count_as_growth():
    samples = [(t * 60.0, 100.0 + 30 * (t // 60)) for t in range(480)]
    assert assess_growth(samples, tolerance_per_hour=1.0).kind == "growing"


def test_shrinking_is_not_growing():
    samples = [(t * 60.0, 500 - t / 10) for t in range(480)]
    assert assess_growth(samples, tolerance_per_hour=0.0).kind == "flat"


def test_a_few_odd_levels_do_not_bend_the_line():
    samples = [(t * 60.0, 100.0) for t in range(480)]
    samples[470:] = [(t, 900.0) for t, _ in samples[470:]]
    assert assess_growth(samples, tolerance_per_hour=1.0).kind == "flat"
    assert baseline.grew(samples, tolerance_per_hour=1.0)


def test_named_idle_stretches_give_the_levels():
    # Under load the figure means nothing; in the last ten minutes of every hour it is at rest.
    pick = random.Random(5)
    samples, idle = [], []
    for minute in range(600):
        resting = minute % 60 >= 50
        level = 100 + 3 * minute / 60
        samples.append((minute * 60.0, level if resting else level + pick.uniform(50, 500)))
        if minute % 60 == 50:
            idle.append((minute * 60.0, (minute + 10) * 60.0))
    verdict = assess_growth(samples, tolerance_per_hour=1.0, idle=idle)
    assert verdict.kind == "growing" and verdict.per_hour == pytest.approx(3, rel=0.02)
    assert len(verdict.levels) == 9  # the first one belongs to the warm-up
    assert assess_growth(samples, tolerance_per_hour=4.0, idle=idle).kind == "flat"
    assert assess_growth(samples, tolerance_per_hour=1.0, idle=idle[:4]).kind == "undecided"


def test_noise_larger_than_the_tolerance_is_undecided():
    kinds = []
    for seed in range(100):
        pick = random.Random(seed)
        samples = [(t * 60.0, 100 + pick.gauss(0, 50)) for t in range(120)]
        verdict = assess_growth(samples, tolerance_per_hour=0.5)
        kinds.append(verdict.kind)
        if verdict.kind == "undecided":
            assert verdict.high > 0.5 and (verdict.low <= 0 or verdict.per_hour <= 0.5)
    assert kinds.count("undecided") >= 85
    assert kinds.count("growing") <= 8


@pytest.mark.parametrize("count", [0, 1, 5])
def test_too_few_samples_are_undecided(count):
    samples = [(float(n), float(n)) for n in range(count)]
    verdict = assess_growth(samples, tolerance_per_hour=1.0)
    assert verdict.kind == "undecided" and verdict.per_hour is None


def test_missing_samples_are_left_out():
    samples = [(t * 60.0, None if t % 3 == 0 else 100.0) for t in range(480)]
    assert assess_growth(samples, tolerance_per_hour=1.0).kind == "flat"
    nothing = [(t * 60.0, None) for t in range(480)]
    assert assess_growth(nothing, tolerance_per_hour=1.0).kind == "undecided"


def test_samples_at_one_moment_are_undecided():
    assert assess_growth([(5.0, 1.0)] * 50, tolerance_per_hour=1.0).kind == "undecided"


@pytest.mark.parametrize(
    ("samples", "options", "reason"),
    [
        ([(1.0, 1.0), (0.0, 1.0)], {}, "order"),
        ([], {"tolerance_per_hour": -1}, "tolerance"),
        ([], {"warmup_share": 1}, "warmup_share"),
        ([], {"windows": 5}, "windows"),
    ],
)
def test_wrong_arguments_are_refused(samples, options, reason):
    with pytest.raises(ValueError, match=reason):
        assess_growth(samples, **{"tolerance_per_hour": 1.0, **options})
