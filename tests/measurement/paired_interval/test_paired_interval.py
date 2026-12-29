import itertools
import math
import random
from fractions import Fraction

import pytest

from velopt.measurement.paired_interval import baseline, paired_bootstrap, sign_flip_test, sign_test
from velopt.measurement.paired_interval.benchmark import trial


@pytest.mark.parametrize(("confidence", "least", "most"), [(0.95, 0.87, 0.99), (0.5, 0.38, 0.62)])
def test_intervals_contain_the_truth_about_as_often_as_promised(confidence, least, most):
    trials, right = 120, 0
    for seed in range(trials):
        pairs = trial(0.9, pairs=20, noise=0.1, seed=seed)
        found = paired_bootstrap(*pairs, confidence=confidence, resamples=200, seed=seed)
        assert found.low <= found.ratio <= found.high
        right += found.low <= 0.9 <= found.high
    assert least <= right / trials <= most


def test_what_both_runs_of_a_pair_share_does_not_matter():
    pick = random.Random(3)
    reference = [pick.uniform(1, 1000) for _ in range(12)]
    candidate = [cost * 0.7 for cost in reference]
    found = paired_bootstrap(reference, candidate)
    assert found.low == pytest.approx(0.7) and found.high == pytest.approx(0.7)
    assert found.clear and found.pairs == 12


def test_more_pairs_and_less_confidence_narrow_the_interval():
    def width(pairs, confidence=0.95):
        found = paired_bootstrap(
            *trial(1.0, pairs, 0.2, seed=1), confidence=confidence, resamples=400
        )
        return found.high - found.low

    assert width(400) < width(100) < width(25)
    assert width(100, 0.5) < width(100, 0.95)


def test_equal_costs_are_not_a_clear_difference():
    found = paired_bootstrap([2.0] * 8, [2.0] * 8)
    assert (found.ratio, found.low, found.high) == (1.0, 1.0, 1.0) and not found.clear


def test_noise_around_one_is_not_clear_and_a_real_gain_is():
    assert not paired_bootstrap(*trial(1.0, 20, 0.2, seed=4)).clear
    assert paired_bootstrap(*trial(0.5, 20, 0.2, seed=4)).clear
    assert paired_bootstrap(*trial(2.0, 20, 0.2, seed=4)).clear


def test_turning_the_question_round_turns_the_answer_round():
    reference, candidate = trial(0.8, 30, 0.1, seed=6)
    one, other = paired_bootstrap(reference, candidate), paired_bootstrap(candidate, reference)
    assert one.ratio == pytest.approx(1 / other.ratio)
    assert one.low == pytest.approx(1 / other.high, rel=0.01)


def test_the_seed_repeats_the_interval():
    pairs = trial(0.9, 20, 0.1, seed=8)
    assert paired_bootstrap(*pairs, seed=1) == paired_bootstrap(*pairs, seed=1)
    assert paired_bootstrap(*pairs, seed=1) != paired_bootstrap(*pairs, seed=2)


@pytest.mark.parametrize(
    ("lower", "higher", "expected"),
    [(8, 0, 2 / 256), (0, 8, 2 / 256), (9, 1, 22 / 1024), (5, 5, 1.0), (0, 0, 1.0), (1, 0, 1.0)],
)
def test_the_sign_test_is_exact(lower, higher, expected):
    reference = [2.0] * (lower + higher) + [3.0] * 4
    candidate = [1.0] * lower + [5.0] * higher + [3.0] * 4  # the last four are equal: left out
    assert sign_test(reference, candidate) == expected


def test_the_sign_test_agrees_with_counting_every_outcome():
    for pairs in range(1, 9):
        outcomes = [sum(flips) for flips in itertools.product((0, 1), repeat=pairs)]
        for wins in range(pairs + 1):
            distance = abs(wins - pairs / 2)
            share = sum(abs(o - pairs / 2) >= distance for o in outcomes) / len(outcomes)
            reference, candidate = [1.0] * pairs, [0.5] * wins + [2.0] * (pairs - wins)
            assert sign_test(reference, candidate) == pytest.approx(share)


def test_the_sign_test_takes_many_pairs():
    assert sign_test([2.0] * 5000, [1.0] * 5000) == 0.0
    assert 0.9 < sign_test([2.0, 1.0] * 2500, [1.0, 2.0] * 2500) <= 1


@pytest.mark.parametrize(
    ("reference", "candidate", "options"),
    [
        ([1.0] * 5, [1.0] * 6, {}),
        ([1.0] * 4, [1.0] * 4, {}),
        ([1.0] * 5, [1.0] * 4 + [0.0], {}),
        ([-1.0] * 5, [1.0] * 5, {}),
        ([1.0] * 5, [1.0] * 5, {"confidence": 1}),
        ([1.0] * 5, [1.0] * 5, {"resamples": 10}),
    ],
)
def test_wrong_arguments_are_refused(reference, candidate, options):
    with pytest.raises(ValueError):
        paired_bootstrap(reference, candidate, **options)


def test_the_sign_test_refuses_lists_that_do_not_pair():
    with pytest.raises(ValueError, match="pairs"):
        sign_test([1.0], [1.0, 2.0])


def test_the_baseline_estimates_the_same_ratio():
    pairs = trial(0.9, 200, 0.02, seed=1)
    assert baseline.ratio(*pairs) == pytest.approx(paired_bootstrap(*pairs).ratio, rel=0.02)


def _every_flip(reference, candidate):
    differences = [b - a for a, b in zip(reference, candidate, strict=True)]
    observed = abs(sum(map(Fraction, differences)))
    hits = sum(
        abs(sum(s * Fraction(d) for s, d in zip(signs, differences, strict=True))) >= observed
        for signs in itertools.product((1, -1), repeat=len(differences))
    )
    return hits / 2 ** len(differences)


@pytest.mark.parametrize("seed", range(25))
def test_sign_flip_equals_counting_every_way_also_with_ties_and_zeros(seed):
    draw = random.Random(seed)
    count = draw.randint(5, 9)
    reference = [float(draw.randint(1, 5)) for _ in range(count)]
    candidate = [float(draw.randint(1, 5)) for _ in range(count)]
    assert sign_flip_test(reference, candidate) == _every_flip(reference, candidate)


def test_sign_flip_uses_the_size_and_counts_ties_of_decimals():
    zero = [0.0] * 6
    assert sign_flip_test(zero, zero) == 1.0
    assert sign_flip_test(zero, [1, 2, 3, 4, 5, 6]) == 2 / 64
    # 0.1 + 0.2 and 0.3 are a tie on paper.
    assert sign_flip_test(zero, [0.1, 0.2, -0.3, 0.0, 0.0, 0.0]) == 1.0
    one_large_loss = [1.0, 1.0, 1.0, 1.0, 1.0, -50.0]
    assert sign_flip_test(zero, one_large_loss) > 0.9 > sign_test(zero, one_large_loss)


def test_sign_flip_random_form_is_near_the_exact_one_and_never_zero():
    reference = [0.0] * 40
    assert sign_flip_test(reference, [1.0] * 40, rounds=999) == 1 / 1000
    candidate = [1.0] * 14 + [-1.0] * 6 + [0.0] * 20
    exact = sum(math.comb(20, k) for k in range(21) if abs(2 * k - 20) >= 8) / 2**20
    found = sign_flip_test(reference, candidate, rounds=4000, seed=1)
    assert found == pytest.approx(exact, abs=0.02)
    assert found == sign_flip_test(reference, candidate, rounds=4000, seed=1)


@pytest.mark.parametrize(
    ("reference", "candidate", "options"),
    [
        ([1.0] * 4, [2.0] * 4, {}),
        ([1.0] * 5, [2.0] * 6, {}),
        ([1.0] * 5, [2.0] * 5, {"rounds": 99}),
        ([1.0] * 5, [float("inf")] * 5, {}),
    ],
)
def test_sign_flip_refuses_what_cannot_be_tested(reference, candidate, options):
    with pytest.raises(ValueError):
        sign_flip_test(reference, candidate, **options)
