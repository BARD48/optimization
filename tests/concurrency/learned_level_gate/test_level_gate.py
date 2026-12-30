import math
import random

import pytest

from velopt.concurrency.learned_level_gate import LevelGate, baseline
from velopt.concurrency.learned_level_gate.benchmark import SUITE


def run(gate, levels, start=0):
    out = []
    for number, level in enumerate(levels, start):
        out.append(gate.push(level, number))
    return out


def passed(results):
    return [frame for result in results for frame in result]


def taught(level=0.6, **options):
    gate = LevelGate(**{"quiet": 0.03, "hang": 3, **options})
    run(gate, ([level] * 10 + [0.01] * 5) * 3)
    assert gate.learned
    return gate


def utterance(gate, level, frames=10, pause=5):
    """How many frames of an utterance of this level passed."""
    results = run(gate, [level] * frames + [0.01] * pause)
    return sum(frame < frames for frame in passed(results))


def test_before_enough_is_learned_everything_passes_at_once():
    gate = LevelGate(quiet=0.03, hang=3)
    levels = [0.01, 0.6, 0.6, 0.6, 0.01, 0.01, 0.01, 0.05, 0.001, 0.9]
    assert run(gate, levels) == [[number] for number in range(len(levels))]
    assert not gate.learned and gate.counts.passed == len(levels)


def test_the_held_beginning_comes_out_whole_and_late_by_a_bounded_delay():
    gate = taught(hold=8, confirm=3)
    soft = [0.1, 0.15, 0.2, 0.22, 0.3, 0.4, 0.5]
    results = run(gate, soft)
    assert results[:6] == [[]] * 6 and results[6] == [0, 1, 2, 3, 4, 5, 6]
    late = [0.1] * 6 + [0.5] * 3
    gate = taught(hold=8)
    assert passed(run(gate, late)) == [] and gate.counts.rejected == 1
    assert run(gate, [0.5], 9) == [[]]  # the run that was rejected opens at three strong frames


def test_background_and_single_clicks_are_dropped():
    gate = taught()
    assert utterance(gate, 0.1) == 0
    assert passed(run(gate, [0.9, 0.01])) == []
    assert gate.counts.rejected == 2 and utterance(gate, 0.6) == 10


def test_a_rejected_run_that_grows_loud_opens_and_loses_nothing_of_the_loud_part():
    gate = taught(hold=5)
    results = run(gate, [0.1] * 12 + [0.6] * 4)
    assert passed(results) == [12, 13, 14, 15]
    assert results[14] == [12, 13, 14]


def test_one_very_loud_event_does_not_shut_out_normal_input():
    gate = taught()
    assert utterance(gate, 50.0, frames=40) == 40
    assert gate.level == pytest.approx(0.6)
    assert utterance(gate, 0.4) == 10
    for _ in range(3):  # even several raise it by one step each at most
        utterance(gate, 50.0)
    assert gate.level <= 0.6 * 1.5**3


def test_a_weaker_genuine_source_is_let_in_after_a_bounded_number_of_tries():
    gate = taught()
    heard = [utterance(gate, 0.15) for _ in range(12)]
    first = next(n for n, count in enumerate(heard) if count)
    assert 3 <= first <= 6 and all(count == 10 for count in heard[first:])
    assert gate.counts.falls >= 1


def test_rejections_that_are_not_in_a_row_do_not_lower_the_level():
    gate = taught()
    for _ in range(20):
        assert utterance(gate, 0.1) == 0
        assert utterance(gate, 0.1) == 0
        assert utterance(gate, 0.6) == 10
    assert gate.counts.falls == 0 and gate.level == pytest.approx(0.6)


def test_a_weaker_source_that_never_pauses_is_not_locked_out():
    gate = taught(measure=20)
    results = run(gate, [0.15] * 400)
    frames = passed(results)
    assert frames and frames[0] < 150 and frames == list(range(frames[0], 400))


def test_the_noise_floor_comes_from_quiet_frames():
    gate = LevelGate(quiet=0.03, hang=3)
    run(gate, [0.025] * 200)
    assert gate.noise == pytest.approx(0.025)
    run(gate, ([0.6] * 10 + [0.025] * 5) * 3)
    assert passed(run(gate, [0.045] * 20)) == []  # above quiet, below twice the noise
    assert gate.counts.rejected == 0


def test_every_frame_comes_out_once_in_order_or_is_counted_as_dropped():
    pick = random.Random(5)
    for _ in range(200):
        gate = LevelGate(quiet=0.03, hang=2, hold=4, confirm=2, learn=1, measure=6)
        frames, out = 0, []
        for _ in range(30):
            level = pick.choice([0.01, 0.05, 0.1, 0.3, 0.6, 5.0])
            for _ in range(pick.randint(1, 8)):
                got = gate.push(level * pick.uniform(0.8, 1.2), frames)
                assert all(frames - frame <= 3 for frame in got)
                out += got
                frames += 1
                assert gate.held <= 4 and len(gate._levels) < 6 and len(gate._history) <= 9
                assert gate.counts.passed + gate.counts.dropped + gate.held == frames
        gate.finish()
        assert out == sorted(set(out))
        assert gate.held == 0 and len(out) == gate.counts.passed
        assert gate.counts.passed + gate.counts.dropped == frames


def test_an_onset_still_held_at_the_end_is_dropped():
    gate = taught()
    run(gate, [0.6, 0.6])
    before = gate.counts.dropped
    gate.finish()
    assert gate.held == 0 and gate.counts.dropped == before + 2


@pytest.mark.parametrize(
    "options",
    [{"quiet": -1}, {"noise_ratio": 0.5}, {"keep": 0}, {"fall": 1}, {"confirm": 9}, {"hang": 0},
     {"patience": 0}, {"learn": 10}, {"max_step": 1}],
)  # fmt: skip
def test_wrong_settings_are_refused(options):
    with pytest.raises(ValueError):
        LevelGate(**{"quiet": 0.03, **options})


def test_wrong_levels_are_refused():
    for level in (-1.0, math.nan, math.inf):
        with pytest.raises(ValueError):
            LevelGate(quiet=0.03).push(level, None)


def test_the_benchmark_variants_differ_as_the_document_says():
    low, _, learned = (v.run(SUITE.datasets["medium"]()) for v in SUITE.variants)
    assert learned.background_starts < low.background_starts
    assert learned.lost_first == 0 and 0 < learned.delay <= 7
    weak = SUITE.datasets["the source gets weaker"]()
    assert SUITE.variants[2].run(weak).lost < SUITE.variants[1].run(weak).lost
    gate = baseline.FixedGate(threshold=0.2, hang=1)
    assert [gate.push(level, level) for level in (0.1, 0.3, 0.1, 0.1)] == [[], [0.3], [0.1], []]
