import statistics

import pytest

from velopt.measurement import noise_floor as from_domain
from velopt.measurement.noise_floor import NoiseFloor, against_noise, baseline, noise_floor
from velopt.measurement.noise_floor.benchmark import noisy


def test_equal_variants_are_seldom_called_different():
    trials = 50
    claims = [against_noise(noisy(1, f"a{n}"), noisy(1, f"b{n}")).verdict for n in range(trials)]
    naive = [baseline.compare(noisy(1, f"a{n}"), noisy(1, f"b{n}"))[1] for n in range(trials)]
    wrong = trials - claims.count("no difference")
    assert wrong <= 8  # a few are expected
    assert trials - naive.count("no difference") > 3 * wrong


@pytest.mark.parametrize(("truth", "verdict"), [(0.8, "lower"), (1.25, "higher")])
def test_a_real_difference_is_found(truth, verdict):
    found = [against_noise(noisy(1, f"a{n}"), noisy(truth, f"b{n}")) for n in range(15)]
    assert [result.verdict for result in found].count(verdict) >= 14
    assert statistics.median(result.ratio for result in found) == pytest.approx(truth, rel=0.03)


def test_more_pairs_lower_the_floor():
    few = statistics.median(noise_floor(noisy(1, f"x{n}"), pairs=8).floor for n in range(5))
    many = statistics.median(noise_floor(noisy(1, f"x{n}"), pairs=80).floor for n in range(5))
    assert many < few / 2


def test_a_constant_cost_has_no_noise():
    known = noise_floor(lambda: 3.0)
    assert known.floor == 0 and known.ratios == (1.0,) * 20
    assert known.verdict(1.0) == "no difference"
    assert known.verdict(0.999) == "lower" and known.verdict(1.001) == "higher"
    assert against_noise(lambda: 3.0, lambda: 3.0).verdict == "no difference"


def test_a_bias_towards_the_second_run_of_a_pair_cancels():
    def biased(cost):
        def run():
            calls.append(cost)
            return cost * (1.2 if len(calls) % 2 == 0 else 1.0)

        return run

    calls = []
    assert against_noise(biased(1.0), biased(1.0)).verdict == "no difference"


def test_the_floor_is_symmetric():
    known = NoiseFloor(0.25, ())
    assert known.verdict(1.25) == known.verdict(1 / 1.25) == "no difference"
    assert known.verdict(1.26) == "higher" and known.verdict(1 / 1.26) == "lower"
    with pytest.raises(ValueError, match="positive"):
        known.verdict(0)


def test_the_same_seed_gives_the_same_floor():
    assert noise_floor(noisy(1, "x"), seed=5) == noise_floor(noisy(1, "x"), seed=5)


def test_the_number_of_runs_is_as_promised():
    runs = {"a": 0, "b": 0}

    def count(name):
        def run():
            runs[name] += 1
            return 1.0

        return run

    against_noise(count("a"), count("b"), pairs=7)
    assert runs == {"a": 21, "b": 7}


def test_wrong_arguments_are_refused():
    with pytest.raises(ValueError, match="pairs"):
        noise_floor(lambda: 1.0, pairs=5)
    for confidence in (0, 1):
        with pytest.raises(ValueError, match="confidence"):
            noise_floor(lambda: 1.0, confidence=confidence)
    for cost in (0.0, -1.0):
        with pytest.raises(ValueError, match="positive"):
            noise_floor(lambda c=cost: c)


def test_an_exception_of_a_variant_passes_through():
    with pytest.raises(ZeroDivisionError):
        against_noise(lambda: 1.0, lambda: 1 / 0)


def test_the_domain_offers_the_function_and_not_its_folder():
    assert from_domain is noise_floor
