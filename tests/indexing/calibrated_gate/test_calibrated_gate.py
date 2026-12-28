import math
import random

import pytest

from velopt.indexing.calibrated_gate import Calibration, Gate, benchmark, choose_threshold


def missed_share(threshold, useful):
    return sum(score < threshold for score in useful) / len(useful)


def test_the_threshold_keeps_to_the_rate_and_a_higher_one_would_not():
    pick = random.Random(1)
    for _ in range(100):
        rate = pick.choice([0.01, 0.05, 0.1, 0.3])
        useful = [
            round(pick.random(), pick.choice([1, 2, 6])) for _ in range(pick.randint(120, 300))
        ]
        useless = [pick.random() * 0.7 for _ in range(50)]
        examples = [(score, True) for score in useful] + [(score, False) for score in useless]
        pick.shuffle(examples)
        found = choose_threshold(iter(examples), miss_rate=rate)
        assert found.missed == sum(score < found.threshold for score in useful)
        assert found.spared == sum(score < found.threshold for score in useless)
        assert (found.useful, found.useless) == (len(useful), 50)
        assert missed_share(found.threshold, useful) <= rate
        higher = [score for score in useful if score > found.threshold]
        if higher:  # counting the new input as well, the next possible one breaks the promise
            below = sum(score < min(higher) for score in useful)
            assert (below + 1) / (len(useful) + 1) > rate


def test_the_promise_holds_on_held_out_data():
    """Averaged over many calibrations, new useful inputs are missed at most at the stated rate."""
    pick = random.Random(7)
    shares = []
    for _ in range(300):
        useful = [pick.betavariate(6, 3) for _ in range(400)]
        found = choose_threshold([(score, True) for score in useful[:200]], miss_rate=0.1)
        shares.append(missed_share(found.threshold, useful[200:]))
    average = sum(shares) / len(shares)
    assert 0.08 < average <= 0.105


def test_scores_equal_to_the_threshold_pass():
    examples = [(0.5, True)] * 80 + [(0.9, True)] * 20
    found = choose_threshold(examples, miss_rate=0.3)
    assert (found.threshold, found.missed) == (0.5, 0)
    assert Gate(found).passes([0.5]) and not Gate(found).passes([math.nextafter(0.5, 0)])


@pytest.mark.parametrize(
    ("count", "rate", "enough"),
    [(49, 0.1, False), (50, 0.1, True), (98, 0.01, False), (99, 0.01, True)],
)
def test_too_few_examples_give_no_threshold(count, rate, enough):
    examples = [(n / count, True) for n in range(count)] + [(0.0, False)] * 500
    found = choose_threshold(examples, miss_rate=rate)
    assert (found is not None) is enough
    if enough:
        assert found.missed <= rate * count


def test_the_minimum_can_be_lowered_but_not_below_what_the_rate_needs():
    examples = [(n / 10, True) for n in range(10)]
    assert choose_threshold(examples, miss_rate=0.5, min_useful=1).missed <= 5
    assert choose_threshold(examples, miss_rate=0.05, min_useful=1) is None
    assert choose_threshold([], miss_rate=0.5, min_useful=1) is None
    assert choose_threshold([(1.0, False)] * 100, miss_rate=0.5) is None


def test_below_the_threshold_the_stage_is_not_called():
    gate = Gate(Calibration(0.6, 100, 5, 100, 80))
    calls = []

    def stage():
        calls.append(1)
        return "done"

    assert gate.run([0.1, 0.59], stage, "skipped") == "skipped" and calls == []
    assert gate.run([], stage, "skipped") == "skipped" and calls == []
    assert gate.run([0.1, 0.6], stage, "skipped") == "done" and calls == [1]
    assert gate.run(iter([0.1, math.nan]), stage, "skipped") == "done"  # in doubt, run


def test_without_a_calibration_everything_passes():
    gate = Gate(None)
    assert gate.passes([-math.inf]) and gate.passes([]) and gate.threshold is None


def test_infinite_scores_have_their_place():
    examples = [(-math.inf, True)] * 5 + [(1.0, True)] * 95
    assert choose_threshold(examples, miss_rate=0.05).threshold == -math.inf
    assert choose_threshold(examples, miss_rate=0.06).threshold == 1.0


def test_bad_examples_and_settings_are_refused():
    with pytest.raises(ValueError, match="NaN"):
        choose_threshold([(math.nan, True)], miss_rate=0.1)
    for rate in (0, 1, -0.1, math.nan):
        with pytest.raises(ValueError, match="miss_rate"):
            choose_threshold([], miss_rate=rate)
    with pytest.raises(ValueError, match="min_useful"):
        choose_threshold([], miss_rate=0.1, min_useful=0)


def test_errors_of_the_stage_are_passed_on():
    def broken():
        raise OSError("no answer")

    with pytest.raises(OSError, match="no answer"):
        Gate(None).run([1.0], broken, None)


def test_the_benchmark_spares_runs_and_loses_little():
    work = benchmark.make(300)
    always, gated = (variant.run(variant.setup(work)) for variant in benchmark.SUITE.variants)
    assert always.runs == 300 and always.missed == 0
    assert gated.runs < 200 and benchmark.same_but_for_misses(always, gated)
